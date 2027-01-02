#!/usr/bin/env bash
# restore-db.sh - restores one database from the backups, on the laptop (docs/OPERATIONS.md,
# section 5; ROADMAP row "Script de restauración de bases").
#
# Always restores under another name (<db>_restaurada), compares the rows of every table with
# the database in use (exact count(*), any schema) and then:
#   - by default (verify): drops the restored database. Nothing in use is touched.
#   - with --swap: asks the operator to type the name of the database, then renames the one in
#     use to <db>_antigua and the restored one to <db> (OPERATIONS 5.1, step 3).
# The source is the local copy (5.1) or, with --server, the main server's volume read over ssh
# (5.2): the plain dump goes to the main server's /dev/shm, never to a disk, and is removed on
# exit whatever happens. The restic key is typed on the main server and never stored.
# Defines svc itself (a script does not see the operator's ~/.bashrc), stops at the first
# error and drops the restored database on any failure.
set -Eeuo pipefail

usage() {
  cat <<'EOF'
Uso: scripts/restore-db.sh [opciones] <instancia_pg> <base>

Restaura <base> desde las copias con el nombre <base>_restaurada y compara las filas de cada
tabla con la base en uso. Por defecto, después borra la restaurada: solo comprueba la copia.
La base en uso solo se toca con --swap y después de escribir su nombre.

  <instancia_pg>     la instancia de Postgres de esa base: pg-laptop, pg-main…
  <base>             la base de datos: ff_laptop…

Opciones:
  --server <alias>   lee la copia del servidor principal (OPERATIONS 5.2) por ssh, con ese alias.
                     Allí te pide la contraseña de sudo y la clave de restic. Sin esta opción,
                     la copia local del portátil (OPERATIONS 5.1).
  --snapshot <id>    una copia concreta, por su ID (por defecto, la más nueva).
  --swap             tras comparar, cambia la base en uso por la restaurada. La de antes queda
                     como <base>_antigua. Para antes la aplicación que la usa.
  --env dev|prod     por defecto, prod.
  -h, --help         esta ayuda.

Va en el portátil, con tu usuario: pide la contraseña de sudo.

Ejemplos:
  scripts/restore-db.sh pg-laptop ff_laptop                  # comprobar la copia local
  scripts/restore-db.sh --server servidor pg-laptop ff_laptop    # comprobar la del servidor
  scripts/restore-db.sh --swap pg-laptop ff_laptop           # restaurar de verdad

Salida: 0 bien (IGUALES, o cambiada con --swap); 1 error; 2 uso incorrecto;
        3 restaurada, pero con tablas distintas de la base en uso (normal si ha cambiado algo
          después de la copia).
EOF
}

die() { echo "restore-db: $*" >&2; exit 1; }
bad_usage() { echo "restore-db: $*" >&2; echo "Ayuda: scripts/restore-db.sh -h" >&2; exit 2; }
svc() { (cd / && sudo -u svc_runner env HOME="$(getent passwd svc_runner | cut -d: -f6)" XDG_RUNTIME_DIR="/run/user/$(id -u svc_runner)" "$@"); }

server='' snapshot=latest swap=0 env=prod
while (($#)); do
  case $1 in
    --server) [[ $# -ge 2 ]] || bad_usage "falta el alias tras --server"; server=$2; shift 2 ;;
    --snapshot) [[ $# -ge 2 ]] || bad_usage "falta el ID tras --snapshot"; snapshot=$2; shift 2 ;;
    --swap) swap=1; shift ;;
    --env) [[ $# -ge 2 ]] || bad_usage "falta dev o prod tras --env"; env=$2; shift 2 ;;
    -h | --help) usage; exit 0 ;;
    --) shift; break ;;
    -*) bad_usage "opción desconocida: $1" ;;
    *) break ;;
  esac
done
[[ $# -eq 2 ]] || bad_usage "hacen falta la instancia de Postgres y la base"
pg=$1 db=$2
[[ $pg =~ ^pg-[a-z0-9][a-z0-9-]*$ ]] || bad_usage "la instancia es pg-<nombre>, por ejemplo pg-laptop: $pg"
[[ $db =~ ^[a-z_][a-z0-9_]*$ ]] || bad_usage "nombre de base no válido: $db"
[[ $env == dev || $env == prod ]] || bad_usage "--env es dev o prod: $env"
[[ $snapshot == latest || $snapshot =~ ^[0-9a-f]{8,64}$ ]] || bad_usage "--snapshot es un ID de restic: $snapshot"
[[ -z $server || $server =~ ^[A-Za-z0-9][A-Za-z0-9._@-]*$ ]] || bad_usage "alias de ssh no válido: $server"

container=$env-$pg
restored=${db}_restaurada
old=${db}_antigua
src=/backup/$pg/pgdump/$db
getent passwd svc_runner >/dev/null || die "no existe el usuario svc_runner: ejecútalo en el portátil"
units=$(getent passwd svc_runner | cut -d: -f6)/.config/containers/systemd

# This must be the laptop: the local backup unit says which restic image to use.
img=$(sudo sed -n 's/^Image=//p' "$units/$env-backup.container" 2>/dev/null || true)
[[ -n $img ]] || die "aquí no está $env-backup.container: ejecútalo en el portátil, con el playbook backup aplicado"
sudo test -e "$units/$container.container" || die "$container no está instalado aquí: ¿es esa la instancia? (svc systemctl --user list-units --all '$env-pg-*')"
# Stopped on demand (docs/START_MODE.md), it is started and stays running: this needs it.
svc systemctl --user is-active --quiet "$container.service" || echo "$container está parado: lo arranco, y se queda en marcha."
svc systemctl --user start "$container.service" || die "$container no arranca. Mira por qué: sudo journalctl _SYSTEMD_USER_UNIT=$container.service -n 50"
deadline=$((SECONDS + 300))
until svc podman healthcheck run "$container" >/dev/null 2>&1 </dev/null; do
  ((SECONDS < deadline)) || die "$container no está sano tras esperar 5 minutos. Mira por qué: sudo journalctl _SYSTEMD_USER_UNIT=$container.service -n 50"
  sleep 3
done
su=$(svc podman exec "$container" printenv POSTGRES_USER)

# Without -i: podman would swallow this script's stdin (the answer to --swap, the restic key).
psql_() { local d=$1; shift; svc podman exec "$container" psql -X -q -U "$su" -d "$d" -v ON_ERROR_STOP=1 -At "$@"; }
db_exists() { [[ $(psql_ postgres -c "SELECT count(*) FROM pg_database WHERE datname = '$1'") == 1 ]]; }
# The container answers and this runs as the operator: only a plain number may reach (( )),
# which would run a $(...) found in the value.
sessions() {
  local count
  count=$(psql_ postgres -c "SELECT count(*) FROM pg_stat_activity WHERE datname = '$1'")
  [[ $count =~ ^(0|[1-9][0-9]{0,11})$ ]] || die "lo que ha respondido $container al contar las conexiones a $1 no es un número. No he tocado la base en uso: mira ese contenedor antes de seguir"
  echo "$count"
}

db_exists "$db" || die "la base $db no existe en $container. Si la has perdido, ./deploy.sh apply postgres la crea vacía; después, repite esto con --swap"
if db_exists "$restored"; then
  die "ya existe $restored, de una prueba anterior. Bórrala y repite: svc podman exec $container dropdb -U $su --force $restored"
fi
if ((swap)); then
  db_exists "$old" && die "ya existe $old, de un cambio anterior. Mira que no la necesitas y bórrala: svc podman exec $container dropdb -U $su $old"
  n=$(sessions "$db")
  ((n == 0)) || die "hay $n conexiones a $db. Para antes la aplicación que la usa (svc systemctl --user stop $env-<aplicación>.service) y cierra pgAdmin"
fi

if [[ -n $server ]]; then
  remote_path=$(sudo sed -n 's/^Environment=BACKUP_REMOTE_PATH=//p' "$units/$env-backup-copy.container" 2>/dev/null || true)
  [[ -n $remote_path ]] || die "no encuentro BACKUP_REMOTE_PATH en $env-backup-copy.container: ¿este portátil envía copias al servidor principal (backup_remote_url)?"
  rdump=/dev/shm/restore-db.$$.dump
  rscript=/dev/shm/restore-db.$$.sh
fi

created=0 swapped=0
cleanup() {
  local rc=$?
  trap - EXIT
  if [[ -n $server ]]; then
    ssh -n "$server" rm -f "$rdump" "$rscript" ||
      echo "AVISO: en $server, borra a mano el volcado sin cifrar: rm -f $rdump $rscript" >&2
  fi
  if ((created && !swapped)); then
    psql_ postgres -c "DROP DATABASE IF EXISTS \"$restored\" WITH (FORCE)" ||
      echo "AVISO: no he podido borrar $restored: svc podman exec $container dropdb -U $su --force $restored" >&2
  fi
  exit "$rc"
}
trap cleanup EXIT

if [[ -n $server ]]; then
  origin="servidor principal ($server)"
  # Runs on the main server, from its /dev/shm: the restic key is read there, at its terminal.
  remote=$(
    cat <<'EOF'
set -Eeuo pipefail
env=$1 img=$2 repo=$3 src=$4 db=$5 snapshot=$6 out=$7
svc() { (cd / && sudo -u svc_runner env HOME="$(getent passwd svc_runner | cut -d: -f6)" XDG_RUNTIME_DIR="/run/user/$(id -u svc_runner)" "$@"); }
svc podman volume exists "$env-backup-server-data" ||
  { echo "En $(hostname) no está el volumen $env-backup-server-data: ¿es el servidor principal?" >&2; exit 1; }
read -rs -p "Clave de restic (en $(hostname)): " key; echo >&2
restic() {
  printf '%s' "$key" | svc podman run --rm -i --network=none -v "$env-backup-server-data:/data:ro" \
    -e "RESTIC_REPOSITORY=/data/$repo" -e RESTIC_PASSWORD_FILE=/dev/stdin "$img" --no-lock "$@"
}
if [[ $snapshot == latest ]]; then restic snapshots --path "$src" --latest 1; else restic snapshots "$snapshot"; fi
install -m 600 /dev/null "$out"
restic dump --path "$src" "$snapshot" "$src/$db.dump" > "$out"
unset key
[[ -s $out ]] || { echo "El volcado ha salido vacío" >&2; exit 1; }
EOF
  )
  # shellcheck disable=SC2029  # the path is chosen here, on purpose
  printf '%s\n' "$remote" | ssh "$server" "umask 077 && cat > $rscript"
  echo "En $server: te pedirá la contraseña de sudo y la clave de restic."
  ssh -t "$server" bash "$rscript" "$env" "$img" "$remote_path" "$src" "$db" "$snapshot" "$rdump"
  psql_ postgres -c "CREATE DATABASE \"$restored\" TEMPLATE template0"
  created=1
  ssh -n "$server" cat "$rdump" |
    svc podman exec -i "$container" pg_restore -U "$su" -d "$restored" --single-transaction --exit-on-error
else
  origin="copia local"
  local_restic() {
    svc podman run --rm --network=none --security-opt label=disable -v "$env-backup-repo:/repo:ro" \
      --secret "$env-backup-restic-password,type=env,target=RESTIC_PASSWORD" -e RESTIC_REPOSITORY=/repo \
      "$img" --no-lock "$@"
  }
  if [[ $snapshot == latest ]]; then local_restic snapshots --path "$src" --latest 1; else local_restic snapshots "$snapshot"; fi
  psql_ postgres -c "CREATE DATABASE \"$restored\" TEMPLATE template0"
  created=1
  local_restic dump --path "$src" "$snapshot" "$src/$db.dump" |
    svc podman exec -i "$container" pg_restore -U "$su" -d "$restored" --single-transaction --exit-on-error
fi
echo "Restaurada en $restored desde la $origin ($snapshot)."

# Exact rows of every user table, as "schema.table|rows". Only names and counts: no data.
counts() {
  svc podman exec -i "$container" psql -X -q -U "$su" -d "$1" -v ON_ERROR_STOP=1 -At <<'SQL' | sort
SET default_transaction_read_only = on;
SELECT format('SELECT %L, count(*) FROM %I.%I', schemaname || '.' || relname, schemaname, relname)
FROM pg_stat_user_tables \gexec
SQL
}
in_use=$(counts "$db")
copy=$(counts "$restored")
[[ -n $copy ]] || die "la base restaurada no tiene ninguna tabla: la copia no sirve"
tables=$(wc -l <<<"$copy")
same=0
if [[ $in_use == "$copy" ]]; then
  same=1
  echo "IGUALES: las $tables tablas tienen las mismas filas en la copia y en la base en uso."
else
  echo "DISTINTAS: tabla | filas en uso | filas en la copia"
  join -t '|' -a 1 -a 2 -e '-' -o 0,1.2,2.2 <(echo "$in_use") <(echo "$copy") | awk -F'|' '$2 != $3'
fi

if ((!swap)); then
  echo "VERIFICADA: la copia se restaura. Borro $restored; la base en uso no se ha tocado."
  ((same)) || exit 3
  exit 0
fi

n=$(sessions "$db")
((n == 0)) || die "ahora hay $n conexiones a $db: para la aplicación y repite. No he cambiado nada"
read -r -p "Escribe $db para cambiarla por la restaurada (la de ahora quedará como $old): " answer || answer=''
[[ $answer == "$db" ]] || die "no coincide: no he cambiado nada"
psql_ postgres -1 -c "ALTER DATABASE \"$db\" RENAME TO \"$old\"" -c "ALTER DATABASE \"$restored\" RENAME TO \"$db\""
swapped=1
cat <<EOF
CAMBIADA: $db es ahora la restaurada; la de antes es $old.
- Deshacer: svc podman exec $container psql -U $su -d postgres -1 -c 'ALTER DATABASE "$db" RENAME TO "$restored"' -c 'ALTER DATABASE "$old" RENAME TO "$db"'
- Los permisos sobre la base (quién se conecta) no van en la copia: ./deploy.sh apply postgres.
- Arranca la aplicación que paraste: svc systemctl --user start $env-<aplicación>.service
- Cuando estés seguro, borra la de antes: svc podman exec $container dropdb -U $su $old
EOF
