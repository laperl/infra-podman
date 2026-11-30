#!/usr/bin/env bash
# Reports the images of playbooks/group_vars/all/images.yml that have a newer version.
# Read only: it asks the registries and changes nothing. Run by the weekly workflow
# image-updates; the operator learns of an update because the run fails (an e-mail).
#
# Each line of images.yml is "<name>_image: "<repository>@sha256:<digest>"  # track: <tag>",
# optionally followed by " line: <line>".
#   - A version tag: an optional prefix of lower case letters and hyphens, then numbers
#     with dots (0.19.1, v1.2.3, version-6.7.9). Newer when the registry has a higher
#     version with the same prefix and shape (x.y.z stays x.y.z; no -rc, -alpine…; for
#     version-6.7.9 neither version-6.8 nor latest). One rule for every image: a new app
#     only needs its line in images.yml.
#   - Any other tag (pg18): it moves with each release; newer when its digest is no
#     longer the pinned one.
#   - A version tag with a line: "# track: v1.108.21 line: v1.108". Only versions of that
#     line count (v1.108.22 yes, v1.111.0 no), for projects that keep several lines at once,
#     like LiteLLM and its long-term support (LTS) line. A higher version outside the line is
#     only a notice in the run and its summary: the run does not fail for it, so no e-mail.
# In both cases it also says if the tag being tracked no longer points to the pinned
# digest (the image was rebuilt under the same version).
#
# Usage: image-updates.sh [images.yml]
# Exit: 0 nothing new; 1 at least one update (each one as ::error with the new digest);
#       2 the file or a registry could not be read.
# SKOPEO overrides the skopeo binary (tests/images/run.sh uses a fake one).
set -euo pipefail

file=${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/playbooks/group_vars/all/images.yml}
skopeo=${SKOPEO:-skopeo}
summary=${GITHUB_STEP_SUMMARY:-/dev/null}
version_re='^([a-z][a-z-]*)?[0-9]+(\.[0-9]+)+$'

# fd 3 is the real stdout: a problem found inside $(…) must still reach the annotations.
exec 3>&1
problem() { echo "::error title=image-updates::$*" >&3; exit 2; }
[[ -r $file ]] || problem "cannot read $file"
command -v "$skopeo" >/dev/null || problem "skopeo not found"

# Reads the index (manifest list) a tag points to. Prints its digest, the same digest
# images.yml pins, and its platforms (D6: the main server needs linux/arm64).
index_of() {
  local raw platforms
  # A file, not $(…): the digest is over the exact bytes, and $(…) drops a final newline.
  raw=$(mktemp)
  "$skopeo" inspect --retry-times 3 --raw "docker://$1" >"$raw" || { rm -f "$raw"; problem "cannot read $1 from the registry"; }
  platforms=$(jq -r '[.manifests[]?.platform | select(.os != "unknown") | "\(.os)/\(.architecture)"] | unique | join(",")' "$raw" 2>/dev/null || true)
  printf 'sha256:%s %s\n' "$(sha256sum "$raw" | cut -d' ' -f1)" "${platforms:-not an index}"
  rm -f "$raw"
}

# Tags with the same shape as $2 (same prefix, same number of parts), highest first. The
# prefix is what comes before the first digit: only [a-z-], so safe inside the pattern.
newer_versions() {
  local repo=$1 current=$2 prefix parts tags
  prefix=${current%%[0-9]*}
  parts=$(tr -cd . <<<"$current" | wc -c)
  tags=$("$skopeo" list-tags --retry-times 3 "docker://$repo") || problem "cannot list the tags of $repo"
  jq -r '.Tags[]' <<<"$tags" | { grep -E "^${prefix}[0-9]+(\.[0-9]+){$parts}$" || true; } | sort -rV
}

lines=0 updates=0
# The backticks are Markdown for the job summary, not commands.
# shellcheck disable=SC2016
printf '| Imagen | Sigue | Fijada | Hay | Digest nuevo | Plataformas |\n| --- | --- | --- | --- | --- | --- |\n' >>"$summary"
while IFS= read -r line; do
  [[ $line =~ ^([a-z0-9_]+)_image:\ *\"([^\"@]+)@(sha256:[0-9a-f]{64})\"\ *#\ *track:\ *([^[:space:]]+)(\ +line:\ *([^[:space:]]+))? ]] || continue
  name=${BASH_REMATCH[1]} repo=${BASH_REMATCH[2]} pinned=${BASH_REMATCH[3]} track=${BASH_REMATCH[4]} only=${BASH_REMATCH[6]}
  lines=$((lines + 1))
  found=$track new='' newer_line=''
  # A line is the start of the tracked version, ending at one of its dots: v1.108 for v1.108.21.
  if [[ -n $only ]] && ! [[ $track =~ $version_re && $track == "$only".* && $only =~ ^([a-z][a-z-]*)?[0-9]+(\.[0-9]+)*$ ]]; then
    problem "${name}_image: line $only must be the start of the tracked version, up to a dot (track: v1.108.21 line: v1.108)"
  fi
  read -r current current_platforms < <(index_of "$repo:$track") || exit 2
  if [[ $track =~ $version_re ]]; then
    versions=$(newer_versions "$repo" "$track")
    highest=$(head -1 <<<"$versions")
    if [[ -n $only ]]; then
      # Versions are digits and dots after a prefix of [a-z-]: the line is safe as a literal.
      in_line=''
      while IFS= read -r v; do
        if [[ $v == "$only".* ]]; then in_line=$v; break; fi
      done <<<"$versions"
      [[ -n $highest && $highest != "${in_line:-$track}" && $(printf '%s\n%s\n' "${in_line:-$track}" "$highest" | sort -V | tail -1) == "$highest" ]] && newer_line=$highest
      highest=$in_line
    fi
    if [[ -n $highest && $highest != "$track" && $(printf '%s\n%s\n' "$track" "$highest" | sort -V | tail -1) == "$highest" ]]; then
      found=$highest
      read -r new platforms < <(index_of "$repo:$highest") || exit 2
      if [[ -n $only ]]; then
        echo "::error title=New version of ${name}_image in its line $only::$repo $highest (images.yml tracks $track). Digest: $new. Platforms: $platforms"
      else
        echo "::error title=New version of ${name}_image::$repo $highest (images.yml tracks $track). Digest: $new. Platforms: $platforms"
      fi
    fi
    if [[ -n $newer_line ]]; then
      echo "::notice title=Newer line of ${name}_image::$repo $newer_line exists; images.yml follows only the line $only. Moving to another line is a decision of its own (docs/IMAGE_UPDATES.md, section 1)"
    fi
  fi
  if [[ -z $new && $current != "$pinned" ]]; then
    new=$current platforms=$current_platforms
    echo "::error title=New image for ${name}_image::$repo:$track now points to $current (images.yml pins $pinned). Platforms: $platforms"
  fi
  # shellcheck disable=SC2016
  if [[ -n $new ]]; then
    updates=$((updates + 1))
    printf '| `%s_image` | `%s` | `%s` | `%s` | `%s` | %s |\n' "$name" "$track${only:+ (línea $only)}" "${pinned:0:19}…" "$found" "$new" "$platforms" >>"$summary"
  else
    echo "ok: ${name}_image is up to date ($repo:$track${only:+, line $only})"
    printf '| `%s_image` | `%s` | `%s` | al día | | |\n' "$name" "$track${only:+ (línea $only)}" "${pinned:0:19}…" >>"$summary"
  fi
  # shellcheck disable=SC2016
  [[ -z $newer_line ]] || printf '| `%s_image` | | | `%s`, otra línea: solo aviso | | |\n' "$name" "$newer_line" >>"$summary"
done <"$file"

((lines > 0)) || problem "no image lines with '# track:' in $file"
if ((updates > 0)); then
  echo "$updates image(s) to update: change the digest in images.yml in a PR (docs/WORKFLOW.md)"
  exit 1
fi
echo "all $lines images are up to date"
