#!/usr/bin/env bash
# Reports the Ansible collections of requirements.yml that have a newer version (R73). Read
# only: it lists the tags of their Git repositories and changes nothing. Run by the weekly
# workflow image-updates; the operator learns of an update because the run fails (an e-mail).
#
# Each collection is two lines, "- name: <https repository>" and
# "version: <commit>  # track: <tag>". Two cases:
#   - A higher version: a tag with more than <tag>, both only numbers with dots (no -rc).
#   - The tag no longer points to the pinned commit. A published version must not change: it
#     is a warning about the repository, not an update.
#
# Usage: collection-updates.sh [requirements.yml]
# Exit: 0 nothing new; 1 something to look at (each one as ::error); 2 the file or a
#       repository could not be read.
set -euo pipefail

file=${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/requirements.yml}
summary=${GITHUB_STEP_SUMMARY:-/dev/null}
problem() { echo "::error title=collection-updates::$*"; exit 2; }
[[ -r $file ]] || problem "cannot read $file"

# The commit of a tag, from "git ls-remote --tags". An annotated tag has its own object, and
# its commit in a second line that ends in ^{}.
commit_of() {
  awk -v ref="refs/tags/$1" '$2 == ref { plain = $1 } $2 == ref "^{}" { peeled = $1 } END { print peeled ? peeled : plain }' <<<"$tags"
}

found=0 news=0 repo=''
printf '\n| Colección | Sigue | Resultado |\n| --- | --- | --- |\n' >>"$summary"
while IFS= read -r line; do
  if [[ $line =~ ^[[:space:]]*-\ name:\ *([^[:space:]]+) ]]; then repo=${BASH_REMATCH[1]}; continue; fi
  [[ $line =~ ^[[:space:]]*version: ]] || continue
  [[ $line =~ ^[[:space:]]*version:\ *([0-9a-f]{40})\ +#\ track:\ ([0-9]+(\.[0-9]+)+)$ ]] \
    || problem "$repo: its version must be a full commit and '# track: <version>': $line"
  pinned=${BASH_REMATCH[1]} track=${BASH_REMATCH[2]} name=$(basename "$repo" .git)
  found=$((found + 1))
  tags=$(git ls-remote --tags -- "$repo") || problem "cannot list the tags of $repo"
  current=$(commit_of "$track")
  [[ -n $current ]] || problem "$repo has no tag $track"
  highest=$({ sed -nE 's#^[0-9a-f]+\trefs/tags/([0-9]+(\.[0-9]+)+)$#\1#p' <<<"$tags"; echo "$track"; } | sort -V | tail -1)
  result='al día'
  if [[ $current != "$pinned" ]]; then
    news=$((news + 1)) result="OJO: la etiqueta apunta ahora a $current"
    echo "::error title=The tag of $name has MOVED::$repo: $track now points to $current, not to the pinned $pinned. A published version must not change: find out why before updating anything"
  fi
  if [[ $highest != "$track" ]]; then
    news=$((news + 1)) result="$result; hay $highest, commit $(commit_of "$highest")"
    echo "::error title=New version of $name::$repo $highest (requirements.yml tracks $track). Commit: $(commit_of "$highest")"
  fi
  [[ $result != 'al día' ]] || echo "ok: $name is up to date ($track)"
  printf '| %s | %s | %s |\n' "$name" "$track" "$result" >>"$summary"
done <"$file"

((found > 0)) || problem "no collection in $file"
((news == 0)) || exit 1
