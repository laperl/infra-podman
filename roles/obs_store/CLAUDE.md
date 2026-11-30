# Rol `obs_store`

El almacén de la observabilidad: VictoriaMetrics y VictoriaLogs (SPEC 4.8, R62). Lee antes [`docs/OBSERVABILITY.md`](../../docs/OBSERVABILITY.md).

- **No se toca:** sus datos son una carpeta de la máquina (`obs_store_dir`), no un volumen de Podman, para que pueda vivir en un disco cifrado y moverse. Ansible nunca formatea, cifra ni monta discos. Al quitarlo (`obs_store_state: absent`), los datos se quedan.
- **Sin healthcheck dentro:** el rol espera a `/health` desde la máquina, sin depender de lo que traiga cada imagen (R62).
- **Cuadros de mando** (R65): instala los de todos los roles (`roles/*/files/dashboards/*.json`) y los del operador (`obs_store_dashboards_extra`) en una carpeta de configuración, no en la de datos. Un fichero que no carga deja la pestaña vacía: se validan antes de cambiar nada (`plugins/filter/dashboards.py`), y tras el `apply` se comprueba que VictoriaMetrics los sirve todos.
- **No se toca la etiqueta SELinux de los cuadros** (`:z` en la unidad, `setype`/`selevel` en `tasks/install.yml`): Ansible crea cuadros con el contenedor en marcha, y con `:Z` no se podrían leer hasta reiniciarlo. El CI no tiene SELinux: se prueba en DEV ([`docs/COMPATIBILITY.md`](../../docs/COMPATIBILITY.md)).
- **Tests:** `tests/quadlet` (copia de referencia de sus unidades), `tests/unit/test_dashboards.py` y el job `obs-store` de `lifecycle` (`tests/lifecycle/check-obs_store.sh`).
