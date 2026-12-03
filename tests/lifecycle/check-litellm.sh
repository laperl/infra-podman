#!/usr/bin/env bash
# LiteLLM on the runner (docs/services/litellm.md, R66), as deployed by the litellm job
# (tests/lifecycle/litellm-vars.yml): the local instance ci on 127.0.0.1:17130 (metrics 17135),
# with the model ci-model of the model server ci-server (172.17.0.1:18998, the model server
# for DEV only: a LiteLLM that answers with mock_response), and the external ciext on 17131 (metrics 17136), with ext-ci.
# Usage: check-litellm.sh <step> [args]
#   running      both healthy, published only on their two ports of 127.0.0.1, readiness answers
#   standard     root of the image, hardening, read-only root, limits, stop timeout, only its way
#                out, its config folder read-only; it cannot write in /app
#   secrets      the keys reach it as environment variables, and podman inspect does not show
#                their values; ci has no provider key, ciext no key of a model server
#   closed       no Admin UI, no API reference, no OpenAPI; offline mode and telemetry off
#   models       /v1/models of each instance is what the inventory says, with its master key;
#                nothing without it
#   chat         end to end: ci answers through its model server (api_base and api_key written
#                by the role); ciext answers with its mock; the model server refuses a request
#                without its key
#   filter       ciext answers 400 "Content blocked" to an IBAN, a DNI and an e-mail, and 200 to
#                a clean message; ci has no filter
#   metrics      each instance serves its metrics on its own port, without the labels that say
#                who calls; every metric its dashboard uses is there
#   logs         JSON lines in the journal, and not the text of any prompt
#   restarted <id>  the container of ci is a new one (StartedAt differs from <id>)
#   report       playbooks/check.yml shows both running and the model server answering (the log)
#   report-down  the same report, with the model server stopped: a problem
#   retired      ci gone, its config.yaml and secrets kept; ciext still serving
#   purged       ci's config folder and own secrets gone; the key of the model server kept
#   destroyed    no LiteLLM container left, nor the model server for DEV only
# The keys are read from files of the runner, never written here: $RUNNER_TEMP/ll-<instance>-auth
# (an "Authorization: Bearer" header for curl -H @file) and $RUNNER_TEMP/pw (every value).
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
as=$here/as-svc.sh
step=${1:-}
ci=dev-litellm-ci
ext=dev-litellm-ciext
dashboard=$here/../../roles/litellm/files/dashboards/litellm.json
fail() { local m="$*"; echo "::error title=check-litellm $step::${m//$'\n'/ | }"; exit 1; }
inspect() { "$as" podman inspect "$1" --format "$2"; }
auth() { echo "${RUNNER_TEMP:?}/ll-$1-auth"; }
port_of() { case $1 in ci) echo 17130 ;; ciext) echo 17131 ;; esac; }
chat() { # chat <instance> <model> <text>: prints the HTTP code and the body
  local body
  body=$(python3 -c 'import json,sys; print(json.dumps({"model": sys.argv[1], "messages": [{"role": "user", "content": sys.argv[2]}]}))' "$2" "$3")
  curl -sS -o "$RUNNER_TEMP/ll-chat.out" -w '%{http_code}' -H @"$(auth "$1")" -H 'Content-Type: application/json' \
    -d "$body" "http://127.0.0.1:$(port_of "$1")/v1/chat/completions"
  echo
  cat "$RUNNER_TEMP/ll-chat.out"
}

case $step in
  running)
    for name in $ci $ext; do
      [[ $("$as" systemctl --user is-active "$name.service") == active ]] || fail "$name.service is not active"
      "$as" podman healthcheck run "$name" >/dev/null || fail "$name is not healthy"
    done
    ports=$("$as" podman port "$ci" | sort | tr '\n' ' ')
    [[ $ports == "4000/tcp -> 127.0.0.1:17130 4001/tcp -> 127.0.0.1:17135 " ]] || fail "ports of ci: '$ports'"
    ports=$("$as" podman port "$ext" | sort | tr '\n' ' ')
    [[ $ports == "4000/tcp -> 127.0.0.1:17131 4001/tcp -> 127.0.0.1:17136 " ]] || fail "ports of ciext: '$ports'"
    for port in 17130 17131; do
      code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$port/health/readiness")
      [[ $code == 200 ]] || fail "/health/readiness on $port says $code"
    done
    host_ip=$(hostname -I | awk '{print $1}')
    for port in 17130 17131 17135 17136; do
      if timeout 5 bash -c "</dev/tcp/$host_ip/$port" 2>/dev/null; then fail "port $port answers on $host_ip"; fi
    done
    ;;
  standard)
    for name in $ci $ext; do
      [[ $(inspect "$name" '{{.EffectiveCaps}}') == "[]" ]] || fail "$name keeps capabilities: $(inspect "$name" '{{.EffectiveCaps}}')"
      inspect "$name" '{{.HostConfig.SecurityOpt}}' | grep -q 'no-new-privileges' || fail "$name: no-new-privileges is not set"
      [[ $(inspect "$name" '{{.HostConfig.ReadonlyRootfs}}') == true ]] || fail "$name: the root is not read-only"
      [[ $("$as" podman exec "$name" id -u </dev/null) == 0 ]] || fail "$name does not run as the root of the image"
      if "$as" podman exec "$name" sh -c 'touch /app/probe' </dev/null 2>/dev/null; then fail "$name can write in /app"; fi
      [[ $(inspect "$name" '{{.HostConfig.Memory}}') == 4294967296 ]] || fail "$name memory limit: $(inspect "$name" '{{.HostConfig.Memory}}')"
      [[ $(inspect "$name" '{{.HostConfig.NanoCpus}}') == 4000000000 ]] || fail "$name CPU limit: $(inspect "$name" '{{.HostConfig.NanoCpus}}')"
      [[ $(inspect "$name" '{{.HostConfig.PidsLimit}}') == 128 ]] || fail "$name pids limit: $(inspect "$name" '{{.HostConfig.PidsLimit}}')"
      [[ $(inspect "$name" '{{.Config.StopTimeout}}') == 70 ]] || fail "$name stop timeout: $(inspect "$name" '{{.Config.StopTimeout}}')"
      # shellcheck disable=SC2016  # a Go template, not a shell expansion
      nets=$(inspect "$name" '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}')
      [[ $nets == "$name-egress-net " ]] || fail "$name networks: '$nets', expected only $name-egress-net"
      mount=$(inspect "$name" '{{range .Mounts}}{{if eq .Destination "/etc/litellm"}}{{.RW}}{{end}}{{end}}')
      [[ $mount == false ]] || fail "$name: /etc/litellm is not mounted read-only ('$mount')"
      "$as" podman exec "$name" sh -c 'test -s /etc/litellm/config.yaml' </dev/null || fail "$name has no config.yaml"
      echo "::notice title=LiteLLM resources ($name)::$("$as" podman stats --no-stream --format '{{.MemUsage}} mem, {{.PIDs}} processes' "$name")"
    done
    ;;
  secrets)
    for name in $ci $ext; do
      # Podman 4.9 shows the value of a type=env secret in podman inspect (Podman 5 hides it):
      # accepted (R66, 2026-12-02). Noted, so a change of behaviour shows.
      if inspect "$name" '{{json .}}' | grep -qF -f "${RUNNER_TEMP:?}/pw"; then
        echo "::notice title=check-litellm secrets::podman inspect $name shows the value of a secret ($(podman --version))"
      fi
      # Nothing of them in what Ansible writes: its unit and its config.yaml.
      home=$(getent passwd svc_runner | cut -d: -f6)
      if sudo cat "$home/.config/containers/systemd/$name.container" "$home/.config/infra-podman/$name/config.yaml" \
          | grep -qF -f "${RUNNER_TEMP:?}/pw"; then fail "the unit or the config.yaml of $name has the value of a secret"; fi
      env=$("$as" podman exec "$name" /app/.venv/bin/python -c \
        'import os; print(" ".join(sorted(k for k in os.environ if k.endswith("_KEY"))))' </dev/null)
      case $name in
        "$ci")  [[ $env == "LITELLM_MASTER_KEY LITELLM_SERVER_CI_SERVER_KEY" ]] || fail "keys in ci: '$env'" ;;
        "$ext") [[ $env == "EXT_CI_API_KEY LITELLM_MASTER_KEY" ]] || fail "keys in ciext: '$env'" ;;
      esac
    done
    ;;
  closed)
    for port in 17130 17131; do
      for path in /docs /redoc /openapi.json; do
        code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$port$path")
        [[ $code != 200 ]] || fail "$path answers 200 on $port"
      done
      # The Admin UI: v1.108 still serves its pages with DISABLE_ADMIN_UI=True, accepted
      # because nobody can log in (R66, 2026-12-02): its login, with the master key as password
      # (the UI accepts it when UI_PASSWORD is unset), must not open a session.
      code=$(curl -s -o "$RUNNER_TEMP/ll-ui.out" -w '%{http_code}' "http://127.0.0.1:$port/ui/")
      if [[ $code == 200 ]] && ! grep -qi 'disabled' "$RUNNER_TEMP/ll-ui.out"; then
        echo "::notice title=check-litellm closed::/ui/ on $port serves the pages of the Admin UI"
      fi
      instance=ci
      [[ $port == 17130 ]] || instance=ciext
      code=$(sed -n 's/^Authorization: Bearer \(.*\)$/username=admin\&password=\1/p' "$(auth "$instance")" \
        | curl -s -o /dev/null -w '%{http_code}' -H 'Content-Type: application/x-www-form-urlencoded' \
          --data-binary @- "http://127.0.0.1:$port/login")
      [[ $code == 401 ]] || fail "POST /login on $port with the master key answers $code, not 401"
    done
    for name in $ci $ext; do
      env=$(inspect "$name" '{{range .Config.Env}}{{println .}}{{end}}')
      for setting in LITELLM_OFFLINE_MODE=true LITELLM_TELEMETRY_DISABLED=true DISABLE_ADMIN_UI=True LITELLM_MODE=PRODUCTION; do
        grep -qx "$setting" <<<"$env" || fail "$name: $setting is not set"
      done
    done
    ;;
  models)
    for instance in ci ciext; do
      got=$(curl -fsS -H @"$(auth "$instance")" "http://127.0.0.1:$(port_of "$instance")/v1/models" \
        | python3 -c 'import json,sys; print(" ".join(sorted(m["id"] for m in json.load(sys.stdin)["data"])))') \
        || fail "/v1/models of $instance does not answer with its master key"
      case $instance in
        ci) [[ $got == ci-model ]] || fail "models of ci: '$got'" ;;
        ciext) [[ $got == ext-ci ]] || fail "models of ciext: '$got'" ;;
      esac
      code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$(port_of "$instance")/v1/models")
      [[ $code == 401 ]] || fail "/v1/models of $instance without a key says $code"
    done
    ;;
  chat)
    out=$(chat ci ci-model 'Say hello')
    [[ $(head -1 <<<"$out") == 200 ]] || fail "ci did not answer through its model server: $out"
    grep -q 'ci answer' <<<"$out" || fail "the answer of ci is not the one of its model server: $out"
    out=$(chat ciext ext-ci 'Say hello')
    [[ $(head -1 <<<"$out") == 200 ]] || fail "ciext did not answer: $out"
    grep -q 'ext answer' <<<"$out" || fail "the answer of ciext is not its mock: $out"
    code=$(curl -s -o /dev/null -w '%{http_code}' http://172.17.0.1:18998/v1/models)
    [[ $code == 401 ]] || fail "the model server answers $code without its key"
    ;;
  filter)
    for text in 'Transfer it to ES91 2100 0418 4502 0005 1332' 'My DNI is 12345678Z' 'Write to someone@example.com'; do
      out=$(chat ciext ext-ci "$text")
      [[ $(head -1 <<<"$out") == 400 ]] || fail "ciext let through '$text': $out"
      grep -q 'Content blocked' <<<"$out" || fail "ciext refused '$text' for another reason: $out"
    done
    out=$(chat ciext ext-ci 'What is the capital of France?')
    [[ $(head -1 <<<"$out") == 200 ]] || fail "ciext refused a clean message: $out"
    out=$(chat ci ci-model 'My DNI is 12345678Z')
    [[ $(head -1 <<<"$out") == 200 ]] || fail "ci, without filter, refused: $out"
    ;;
  metrics)
    names=$(python3 -c 'import json,re,sys; d=json.load(open(sys.argv[1])); print(" ".join(sorted({n for r in d["rows"] for p in r["panels"] for e in p["expr"] for n in re.findall(r"litellm_[a-z_]+", e)})))' "$dashboard")
    all=""
    for port in 17135 17136; do
      # /metrics/, with the slash: /metrics only redirects there.
      metrics=$(curl -fsS "http://127.0.0.1:$port/metrics/") || fail "no metrics on $port"
      grep -q '^litellm_proxy_total_requests_metric_total' <<<"$metrics" \
        || {
          instance=ci; name=$ci
          [[ $port == 17135 ]] || { instance=ciext; name=$ext; }
          main=$(curl -sS -H @"$(auth "$instance")" "http://127.0.0.1:$(port_of "$instance")/metrics/" | grep -o '^litellm_[a-z_]*' | sort -u | tr '\n' ' ' | cut -c1-500)
          files=$("$as" podman exec "$name" sh -c 'ls /var/litellm/prometheus | head -20' </dev/null | tr '\n' ' ')
          fail "port $port counts no request. It serves: $(grep -o '^[a-z_]*' <<<"$metrics" | sort -u | tr '\n' ' ' | cut -c1-400). /metrics/ on its API port: $main. Files of its processes: $files"
        }
      for label in hashed_api_key api_key_alias user_email client_ip; do
        if grep -q "[{,]$label=" <<<"$metrics"; then fail "port $port serves the label $label"; fi
      done
      all+=$metrics$'\n'
    done
    # A counter appears with its first event: the failures, on ciext (its filter said 400).
    for name in $names; do
      grep -q "^$name" <<<"$all" || fail "its dashboard uses $name, and no instance serves it"
    done
    ;;
  logs)
    lines=$(sudo journalctl _SYSTEMD_USER_UNIT=$ci.service -o cat --no-pager)
    [[ -n $lines ]] || fail "nothing of $ci in the journal"
    grep -q '^{' <<<"$lines" || fail "no JSON line of $ci in the journal: $(tail -3 <<<"$lines")"
    both=$(sudo journalctl _SYSTEMD_USER_UNIT=$ci.service + _SYSTEMD_USER_UNIT=$ext.service -o cat --no-pager)
    for text in 'Say hello' 'capital of France' 12345678Z; do
      if grep -qF "$text" <<<"$both"; then fail "the journal of LiteLLM has the text of a prompt ('$text')"; fi
    done
    ;;
  restarted)
    before=${2:?the StartedAt of before}
    [[ $(inspect "$ci" '{{.State.StartedAt}}') != "$before" ]] || fail "a new config.yaml did not restart $ci"
    "$as" podman exec "$ci" /app/.venv/bin/python -c \
      "import sys; sys.exit('request_timeout: 300' not in open('/etc/litellm/config.yaml').read())" </dev/null \
      || fail "$ci does not see its new config.yaml"
    ;;
  report)
    log=${2:?the log of playbooks/check.yml}
    for name in $ci $ext; do
      grep -q "$name: en marcha, sano" "$log" || fail "the report does not show $name running and healthy: $(grep "$name" "$log" | head -3)"
    done
    grep -q 'ci-server en 172.17.0.1:18998 (para litellm): responde' "$log" || fail "the report does not show the model server answering"
    if grep -q 'falta el secreto dev-litellm\|falta el secreto dev-ci-server' "$log"; then fail "the report says a secret of LiteLLM is missing"; fi
    ;;
  report-down)
    log=${2:?the log of playbooks/check.yml}
    grep -q 'ci-server (172.17.0.1:18998) no responde: lo necesita litellm' "$log" \
      || fail "the report does not count the model server that does not answer: $(grep -A3 'SERVICIOS DE FUERA' "$log")"
    ;;
  retired)
    if "$as" podman container exists "$ci"; then fail "$ci still exists"; fi
    home=$(getent passwd svc_runner | cut -d: -f6)
    sudo test -s "$home/.config/infra-podman/$ci/config.yaml" || fail "the config.yaml of ci went with the retire"
    "$as" podman secret exists dev-litellm-ci-master-key || fail "the master key of ci went with the retire"
    "$as" podman healthcheck run "$ext" >/dev/null || fail "$ext is not healthy after retiring ci"
    ;;
  purged)
    home=$(getent passwd svc_runner | cut -d: -f6)
    if sudo test -e "$home/.config/infra-podman/$ci"; then fail "the config folder of ci is still there"; fi
    if "$as" podman secret exists dev-litellm-ci-master-key; then fail "the master key of ci is still there"; fi
    if "$as" podman network exists "$ci-egress-net"; then fail "the way out of ci is still there"; fi
    "$as" podman secret exists dev-ci-server-api-key || fail "the purge deleted the key of the model server"
    ;;
  destroyed)
    for name in $ci $ext dev-onlydev-model-server; do
      if "$as" podman container exists "$name"; then fail "$name still exists"; fi
    done
    ;;
  *) echo "usage: $0 running|standard|secrets|closed|models|chat|filter|metrics|logs|restarted <id>|report <log>|report-down <log>|retired|purged|destroyed" >&2; exit 2 ;;
esac
echo "ok: $step"
