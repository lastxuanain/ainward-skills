#!/usr/bin/env bash
set -euo pipefail

# Sync symlinks from skills/ and hosts/<target>/agents/ into local coding agent directories (macOS Bash 3.2+ & Linux).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd -P)"
SKILLS_ROOT="$REPO_ROOT/skills"
HOSTS_ROOT="$REPO_ROOT/hosts"
LOCAL_CONFIG="$REPO_ROOT/.link.local"
KNOWN_TARGETS="antigravity claude codex opencode cursor"

TARGETS_CSV=""; SKILLS_CSV=""; EXCLUDE_CSV=""
PRUNE="false"; UNLINK="false"; DRY_RUN="false"; STATUS_ONLY="false"; USE_LOCAL="true"; LINK_AGENTS="true"
SEEN_CLI_EXCLUDE=0

usage() {
  cat <<'EOF'
Usage: ./scripts/link.sh [options]

  --targets <csv>   Target tools (antigravity,claude,codex,opencode,cursor),
                    explicit alias 'agents' (~/.agents/skills), or custom paths
  --skills <csv>    Skill names to include (default: all under skills/)
  --exclude <csv>   Skill names to skip (e.g. frontend-craft)
  --with-agents     Sync host-native subagent adapters for selected skills (default)
  --no-agents       Skip syncing host-native subagent adapters (claude/codex/opencode/cursor)
  --prune           Remove excluded repo symlinks (broken repo symlinks are always cleaned)
  --no-prune        Keep excluded repo symlinks
  --unlink          Remove all symlinks pointing into this repo from selected targets
  --status          Show current link state without making changes
  --dry-run, -n     Preview planned actions without modifying the filesystem
  --no-local        Ignore optional .link.local config in repo root
  -h, --help        Show this help message
EOF
}

trim() { local s="${1#"${1%%[![:space:]]*}"}"; printf '%s' "${s%"${s##*[![:space:]]}"}"; }

target_dir_for() {
  case "$1" in
    antigravity) printf '%s/.gemini/config/skills' "$HOME" ;;
    claude)      printf '%s/.claude/skills' "$HOME" ;;
    codex)       printf '%s/.codex/skills' "$HOME" ;;
    opencode)    printf '%s/.config/opencode/skills' "$HOME" ;;
    cursor)      printf '%s/.cursor/skills' "$HOME" ;;
    agents)      printf '%s/.agents/skills' "$HOME" ;;
    "~")         printf '%s' "$HOME" ;;
    "~/"*)       printf '%s/%s' "$HOME" "${1#~/}" ;;
    /*)          printf '%s' "$1" ;;
    *)           return 1 ;;
  esac
}

agent_target_dir_for() {
  case "$1" in
    claude)   printf '%s/.claude/agents' "$HOME" ;;
    codex)    printf '%s/.codex/agents' "$HOME" ;;
    opencode) printf '%s/.config/opencode/agents' "$HOME" ;;
    cursor)   printf '%s/.cursor/agents' "$HOME" ;;
    *)        return 1 ;;
  esac
}

agent_source_dir_for() {
  case "$1" in
    claude)   printf '%s/claude/agents' "$HOSTS_ROOT" ;;
    codex)    printf '%s/codex/agents' "$HOSTS_ROOT" ;;
    opencode) printf '%s/opencode/agents' "$HOSTS_ROOT" ;;
    cursor)   printf '%s/cursor/agents' "$HOSTS_ROOT" ;;
    *)        return 1 ;;
  esac
}

antigravity_plugins_json_has_suite() {
  local cfg="$HOME/.gemini/config/plugins.json"
  [ -f "$cfg" ] || return 1
  if command -v python3 >/dev/null 2>&1; then
    python3 - "$cfg" "$HOME" <<'PY' >/dev/null 2>&1
import json, os, sys

cfg_path, home = sys.argv[1], sys.argv[2]

def expand(p, base_dir):
    if p == "~":
        return home
    if p.startswith("~/"):
        return os.path.join(home, p[2:])
    if os.path.isabs(p):
        return p
    return os.path.join(base_dir, p)

def norm_path(p):
    return os.path.normpath(p).replace("\\", "/").rstrip("/")

def matches_filter(name, full_path, patterns, base_dir):
    if not isinstance(patterns, list):
        return False
    norm = norm_path(full_path)
    real_norm = norm_path(os.path.realpath(full_path))
    for pat in patterns:
        if not isinstance(pat, str) or not pat.strip():
            continue
        raw = pat.strip()
        if raw == "~" or raw.startswith("~/"):
            exp = expand(raw, base_dir)
            p = norm_path(exp)
            if norm == p or real_norm == norm_path(os.path.realpath(exp)):
                return True
            continue
        if raw.startswith("/"):
            p = norm_path(raw)
            if not p:
                continue
            if os.path.exists(raw):
                if norm == p or real_norm == norm_path(os.path.realpath(raw)):
                    return True
            else:
                # Leading '/' on non-existent path acts as a segment-boundary suffix per Antigravity json_configs spec.
                if norm == p or real_norm == p or norm.endswith(p) or real_norm.endswith(p):
                    return True
            continue
        p = norm_path(raw.replace("\\", "/"))
        if not p or p == ".":
            continue
        if "/" in p:
            seg = "/" + p
            if norm == p or real_norm == p or norm.endswith(seg) or real_norm.endswith(seg):
                return True
        elif name == p:
            return True
    return False

def is_suite_dir(dpath, dname):
    pj = os.path.join(dpath, "plugin.json")
    if not os.path.isfile(pj):
        return False
    try:
        with open(pj, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            declared = data.get("name")
            if isinstance(declared, str) and declared.strip():
                return declared.strip() == "ainward-skills"
    except Exception:
        pass
    return dname == "ainward-skills"

def collect_suite_candidates(path, visiting, depth=0):
    if depth > 5:
        return []
    real = os.path.realpath(path)
    if real in visiting or not os.path.isfile(real):
        return []
    try:
        with open(real, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return []
    if not isinstance(data, dict):
        return []

    found = []
    base_dir = os.path.dirname(real)
    next_visiting = visiting | {real}

    entries = data.get("entries")
    if isinstance(entries, list):
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
                continue
            root = expand(entry["path"], base_dir)
            if not os.path.isdir(root):
                continue
            inc = entry.get("include_only")
            exc = entry.get("exclude")
            if isinstance(inc, list):
                for item in inc:
                    if not isinstance(item, str):
                        continue
                    cleaned = item.strip().replace("\\", "/").rstrip("/")
                    if not cleaned or cleaned.startswith("/") or ".." in cleaned.split("/"):
                        continue
                    cand = os.path.join(root, cleaned)
                    name = os.path.basename(cleaned)
                    if os.path.isdir(cand) and not matches_filter(name, cand, exc, base_dir) and is_suite_dir(cand, name):
                        found.append((name, cand))
            elif inc is None:
                try:
                    for name in os.listdir(root):
                        cand = os.path.join(root, name)
                        if os.path.isdir(cand) and not matches_filter(name, cand, exc, base_dir) and is_suite_dir(cand, name):
                            found.append((name, cand))
                except OSError:
                    pass

    inherits = data.get("inherits")
    if isinstance(inherits, list):
        for inh in inherits:
            if not isinstance(inh, dict) or not isinstance(inh.get("path"), str):
                continue
            inh_inc = inh.get("include_only")
            if inh_inc is not None and not isinstance(inh_inc, list):
                continue
            inh_exc = inh.get("exclude")
            inh_path = expand(inh["path"], base_dir)
            for name, cand in collect_suite_candidates(inh_path, next_visiting, depth + 1):
                if matches_filter(name, cand, inh_exc, base_dir):
                    continue
                if isinstance(inh_inc, list) and not matches_filter(name, cand, inh_inc, base_dir):
                    continue
                found.append((name, cand))

    return found

sys.exit(0 if collect_suite_candidates(cfg_path, set()) else 1)
PY
    return $?
  fi
  grep -q '"ainward-skills"' "$cfg" 2>/dev/null && ! grep -q '"exclude"[^]]*"ainward-skills"' "$cfg" 2>/dev/null
}

has_full_native_plugin() {
  case "$1" in
    antigravity)
      [ -e "$HOME/.gemini/config/plugins/ainward-skills" ] \
        || [ -L "$HOME/.gemini/config/plugins/ainward-skills" ] \
        || antigravity_plugins_json_has_suite
      return $? ;;
    claude)
      [ -f "$HOME/.claude/plugins/installed_plugins.json" ] \
        && grep -q '"ainward-skills@' "$HOME/.claude/plugins/installed_plugins.json" 2>/dev/null
      return $? ;;
    *)
      return 1 ;;
  esac
}

warn_plugin_coexistence() {
  case "$1" in
    antigravity)
      if [ -e "$HOME/.gemini/config/plugins/ainward-skills" ] || [ -L "$HOME/.gemini/config/plugins/ainward-skills" ]; then
        echo "  NOTE    Antigravity plugin also exists at ~/.gemini/config/plugins/ainward-skills (already bundles skills + agents/agent-review.md); run --targets antigravity --unlink to avoid duplicate discovery"
      elif antigravity_plugins_json_has_suite; then
        echo "  NOTE    Antigravity plugin is also registered via ~/.gemini/config/plugins.json (already bundles skills + agents/agent-review.md); run --targets antigravity --unlink to avoid duplicate discovery"
      fi ;;
    claude)
      if [ -f "$HOME/.claude/plugins/installed_plugins.json" ] && grep -q '"ainward-skills@' "$HOME/.claude/plugins/installed_plugins.json" 2>/dev/null; then
        echo "  NOTE    Claude Code plugin ainward-skills@* is also installed (bundles /ainward-skills:<skill> + ainward-skills:agent-review); run --targets claude --unlink to avoid duplicate registration"
      fi ;;
    codex)
      if [ -d "$HOME/.codex/plugins/cache/ainward-skills/ainward-skills" ]; then
        echo "  NOTE    Codex plugin ainward-skills@ainward-skills is also installed (bundles skills only; link.sh adds ~/.codex/agents/agent-review.toml); run --targets codex --unlink if you prefer the plugin alone"
      fi ;;
  esac
}

csv_contains() {
  local old_ifs="$IFS" item; IFS=','
  for item in $1; do
    item="$(trim "$item")"
    if [ -n "$item" ] && [ "$item" = "$2" ]; then IFS="$old_ifs"; return 0; fi
  done
  IFS="$old_ifs"; return 1
}

resolve_link_target() {
  local link_path="$1" raw dir parent
  raw="$(readlink "$link_path")" || return 1
  dir="$(dirname "$raw")"
  case "$raw" in
    /*) parent="$(cd -P "$dir" 2>/dev/null && pwd -P)" || { printf '%s' "$raw"; return 0; } ;;
    *)  parent="$(cd -P "$(dirname "$link_path")" 2>/dev/null && cd -P "$dir" 2>/dev/null && pwd -P)" \
          || parent="$(cd "$(dirname "$link_path")" 2>/dev/null && cd "$dir" 2>/dev/null && pwd -P)" \
          || { printf '%s/%s' "$(dirname "$link_path")" "$raw"; return 0; } ;;
  esac
  printf '%s/%s' "$parent" "$(basename "$raw")"
}

is_repo_symlink() {
  [ -L "$1" ] || return 1
  case "$(resolve_link_target "$1")" in "$SKILLS_ROOT"/*) return 0 ;; *) return 1 ;; esac
}

is_repo_agent_symlink() {
  [ -L "$1" ] || return 1
  case "$(resolve_link_target "$1")" in "$HOSTS_ROOT"/*) return 0 ;; *) return 1 ;; esac
}

load_local_config() {
  [ -f "$LOCAL_CONFIG" ] || return 0
  local line key val
  while IFS= read -r line || [ -n "$line" ]; do
    line="$(trim "$line")"
    case "$line" in ""|\#*) continue ;; *=*) ;; *) continue ;; esac
    key="$(trim "${line%%=*}")"; val="$(trim "${line#*=}")"
    case "$val" in \"*\") val="${val#\"}"; val="${val%\"}" ;; \'*\') val="${val#\'}"; val="${val%\'}" ;; esac
    case "$key" in
      TARGETS) TARGETS_CSV="$val" ;;
      SKILLS)  SKILLS_CSV="$val" ;;
      EXCLUDE) EXCLUDE_CSV="$val" ;;
      PRUNE)
        case "$val" in
          true|1|yes) PRUNE="true" ;; false|0|no) PRUNE="false" ;;
          *) echo "Error: invalid PRUNE value '$val' in $LOCAL_CONFIG" >&2; exit 1 ;;
        esac ;;
      AGENTS)
        case "$val" in
          true|1|yes) LINK_AGENTS="true" ;; false|0|no) LINK_AGENTS="false" ;;
          *) echo "Error: invalid AGENTS value '$val' in $LOCAL_CONFIG" >&2; exit 1 ;;
        esac ;;
      *) echo "Warning: ignoring unknown key '$key' in $LOCAL_CONFIG" >&2 ;;
    esac
  done < "$LOCAL_CONFIG"
}

for arg in "$@"; do if [ "$arg" = "--no-local" ]; then USE_LOCAL="false"; fi; done
if [ "$USE_LOCAL" = "true" ]; then load_local_config; fi

while [ $# -gt 0 ]; do
  case "$1" in
    --targets)     [ $# -ge 2 ] || { echo "Error: --targets requires a value" >&2; exit 1; }; TARGETS_CSV="$2"; shift 2 ;;
    --targets=*)   TARGETS_CSV="${1#--targets=}"; shift ;;
    --skills)      [ $# -ge 2 ] || { echo "Error: --skills requires a value" >&2; exit 1; }; SKILLS_CSV="$2"; shift 2 ;;
    --skills=*)    SKILLS_CSV="${1#--skills=}"; shift ;;
    --exclude)     [ $# -ge 2 ] || { echo "Error: --exclude requires a value" >&2; exit 1; }
                   if [ "$SEEN_CLI_EXCLUDE" -eq 0 ]; then EXCLUDE_CSV=""; SEEN_CLI_EXCLUDE=1; fi
                   EXCLUDE_CSV="${EXCLUDE_CSV:+$EXCLUDE_CSV,}$2"; shift 2 ;;
    --exclude=*)   if [ "$SEEN_CLI_EXCLUDE" -eq 0 ]; then EXCLUDE_CSV=""; SEEN_CLI_EXCLUDE=1; fi
                   EXCLUDE_CSV="${EXCLUDE_CSV:+$EXCLUDE_CSV,}${1#--exclude=}"; shift ;;
    --with-agents|--agents) LINK_AGENTS="true"; shift ;;
    --no-agents)   LINK_AGENTS="false"; shift ;;
    --prune)       PRUNE="true"; shift ;;
    --no-prune)    PRUNE="false"; shift ;;
    --unlink)      UNLINK="true"; shift ;;
    --status)      STATUS_ONLY="true"; shift ;;
    --dry-run|-n)  DRY_RUN="true"; shift ;;
    --no-local)    shift ;;
    -h|--help)     usage; exit 0 ;;
    *)             echo "Error: unknown option '$1'" >&2; usage >&2; exit 1 ;;
  esac
done

[ -d "$SKILLS_ROOT" ] || { echo "Error: skills directory not found at $SKILLS_ROOT" >&2; exit 1; }

SELECTED_SKILLS=()
if [ -n "$SKILLS_CSV" ]; then
  old_ifs="$IFS"; IFS=','
  for req in $SKILLS_CSV; do
    req="$(trim "$req")"; [ -z "$req" ] && continue
    [ -f "$SKILLS_ROOT/$req/SKILL.md" ] || { IFS="$old_ifs"; echo "Error: skill '$req' not found under $SKILLS_ROOT" >&2; exit 1; }
    csv_contains "$EXCLUDE_CSV" "$req" || SELECTED_SKILLS+=("$req")
  done
  IFS="$old_ifs"
else
  for d in "$SKILLS_ROOT"/*; do
    if [ -d "$d" ] && [ -f "$d/SKILL.md" ]; then
      skill="$(basename "$d")"; csv_contains "$EXCLUDE_CSV" "$skill" || SELECTED_SKILLS+=("$skill")
    fi
  done
fi

TARGETS=()
EXPLICIT_TARGETS="false"
if [ -n "$TARGETS_CSV" ]; then
  EXPLICIT_TARGETS="true"
  old_ifs="$IFS"; IFS=','
  for t in $TARGETS_CSV; do
    t="$(trim "$t")"; [ -z "$t" ] && continue
    target_dir_for "$t" >/dev/null 2>&1 || { IFS="$old_ifs"; echo "Error: unknown target '$t'" >&2; exit 1; }
    TARGETS+=("$t")
  done
  IFS="$old_ifs"
else
  for t in $KNOWN_TARGETS; do
    tdir="$(target_dir_for "$t")"; if [ -d "$(dirname "$tdir")" ]; then TARGETS+=("$t"); fi
  done
fi
[ ${#TARGETS[@]} -gt 0 ] || { echo "No target coding agent directories detected. Pass --targets <csv>." >&2; exit 1; }

SELECTED_CSV=""
for skill in "${SELECTED_SKILLS[@]+${SELECTED_SKILLS[@]}}"; do SELECTED_CSV="${SELECTED_CSV:+$SELECTED_CSV,}$skill"; done

CNT_LINKED=0; CNT_OK=0; CNT_PRUNED=0; CNT_SKIPPED=0; CNT_MISSING=0
AG_LINKED=0; AG_OK=0; AG_PRUNED=0; AG_SKIPPED=0; AG_MISSING=0; AG_SEEN=0
prefix_dry=""; if [ "$DRY_RUN" = "true" ]; then prefix_dry="[dry-run] "; fi

for target in "${TARGETS[@]}"; do
  tdir="$(target_dir_for "$target")"; echo "==> $target ($tdir)"
  if [ "$UNLINK" = "false" ]; then
    warn_plugin_coexistence "$target"
    if [ "$EXPLICIT_TARGETS" = "false" ] && [ "$STATUS_ONLY" = "false" ] && has_full_native_plugin "$target"; then
      echo "  SKIP    $target (full native plugin already installed; pass --targets $target to force symlinks or --targets $target --unlink to remove old symlinks)"
      continue
    fi
    if [ "$target" = "antigravity" ] && ! has_full_native_plugin "antigravity" && [ "$LINK_AGENTS" = "true" ] && csv_contains "$SELECTED_CSV" "agent-review"; then
      echo "  NOTE    Antigravity link.sh syncs skills only (omits native read-only agents/agent-review.md); register this clone in ~/.gemini/config/plugins.json for host-enforced read-only review"
    fi
    if [ "$STATUS_ONLY" = "false" ] && [ ! -d "$tdir" ]; then
      echo "  ${prefix_dry}MKDIR   $tdir"; if [ "$DRY_RUN" = "false" ]; then mkdir -p "$tdir"; fi
    fi
    for skill in "${SELECTED_SKILLS[@]+${SELECTED_SKILLS[@]}}"; do
      src="$SKILLS_ROOT/$skill"; dest="$tdir/$skill"
      if [ -L "$dest" ]; then
        if [ "$(resolve_link_target "$dest")" = "$src" ] && [ -d "$dest" ]; then
          if [ "$STATUS_ONLY" = "true" ]; then echo "  OK      $skill -> $(readlink "$dest")"; else echo "  OK      $skill"; fi
          CNT_OK=$((CNT_OK + 1))
        elif [ "$STATUS_ONLY" = "false" ] && is_repo_symlink "$dest"; then
          echo "  ${prefix_dry}RELINK  $skill -> $src (was $(readlink "$dest"))"
          if [ "$DRY_RUN" = "false" ]; then ln -sfn "$src" "$dest"; fi; CNT_LINKED=$((CNT_LINKED + 1))
        else
          if [ "$STATUS_ONLY" = "true" ]; then echo "  OTHER   $skill -> $(readlink "$dest")"; else echo "  SKIP    $skill (foreign symlink -> $(readlink "$dest"))"; fi
          CNT_SKIPPED=$((CNT_SKIPPED + 1))
        fi
      elif [ -e "$dest" ]; then
        if [ "$STATUS_ONLY" = "true" ]; then echo "  LOCAL   $skill (non-symlink exists)"; else echo "  SKIP    $skill (existing non-symlink at $dest)"; fi
        CNT_SKIPPED=$((CNT_SKIPPED + 1))
      elif [ "$STATUS_ONLY" = "true" ]; then
        echo "  MISSING $skill"; CNT_MISSING=$((CNT_MISSING + 1))
      else
        echo "  ${prefix_dry}LINK    $skill -> $src"
        if [ "$DRY_RUN" = "false" ]; then ln -s "$src" "$dest"; fi; CNT_LINKED=$((CNT_LINKED + 1))
      fi
    done
  fi
  if [ -d "$tdir" ]; then
    for entry in "$tdir"/*; do
      is_repo_symlink "$entry" || continue; ename="$(basename "$entry")"
      if [ "$UNLINK" = "true" ]; then
        echo "  ${prefix_dry}UNLINK  $ename -> $(readlink "$entry")"
        if [ "$DRY_RUN" = "false" ]; then rm "$entry"; fi; CNT_PRUNED=$((CNT_PRUNED + 1))
      elif ! csv_contains "$SELECTED_CSV" "$ename"; then
        if [ "$STATUS_ONLY" = "true" ]; then
          echo "  STALE   $ename -> $(readlink "$entry")"
        elif [ ! -d "$entry" ] || [ "$PRUNE" = "true" ]; then
          echo "  ${prefix_dry}PRUNE   $ename -> $(readlink "$entry")"
          if [ "$DRY_RUN" = "false" ]; then rm "$entry"; fi; CNT_PRUNED=$((CNT_PRUNED + 1))
        fi
      fi
    done
  fi

  # Optional host-native subagent adapters (claude/codex/opencode/cursor), coupled to selected skills.
  adir="$(agent_target_dir_for "$target" 2>/dev/null || true)"
  asrc_dir="$(agent_source_dir_for "$target" 2>/dev/null || true)"
  if [ -n "$adir" ] && [ -n "$asrc_dir" ] && [ -d "$asrc_dir" ]; then
    DESIRED_AGENTS_CSV=""
    if [ "$UNLINK" = "false" ] && [ "$LINK_AGENTS" = "true" ]; then
      DESIRED_AGENT_FILES=()
      for af in "$asrc_dir"/*; do
        [ -f "$af" ] || continue
        aname="$(basename "$af")"
        askill="${aname%.*}"
        if csv_contains "$SELECTED_CSV" "$askill"; then
          DESIRED_AGENT_FILES+=("$af")
          DESIRED_AGENTS_CSV="${DESIRED_AGENTS_CSV:+$DESIRED_AGENTS_CSV,}$aname"
        fi
      done
      if [ ${#DESIRED_AGENT_FILES[@]} -gt 0 ]; then
        AG_SEEN=1
        if [ "$STATUS_ONLY" = "false" ] && [ ! -d "$adir" ]; then
          echo "  ${prefix_dry}MKDIR   $adir"; if [ "$DRY_RUN" = "false" ]; then mkdir -p "$adir"; fi
        fi
        for src in "${DESIRED_AGENT_FILES[@]}"; do
          aname="$(basename "$src")"; dest="$adir/$aname"
          if [ -L "$dest" ]; then
            if [ "$(resolve_link_target "$dest")" = "$src" ] && [ -f "$dest" ]; then
              if [ "$STATUS_ONLY" = "true" ]; then echo "  OK      agent:$aname -> $(readlink "$dest")"; else echo "  OK      agent:$aname"; fi
              AG_OK=$((AG_OK + 1))
            elif [ "$STATUS_ONLY" = "false" ] && is_repo_agent_symlink "$dest"; then
              echo "  ${prefix_dry}RELINK  agent:$aname -> $src (was $(readlink "$dest"))"
              if [ "$DRY_RUN" = "false" ]; then ln -sfn "$src" "$dest"; fi; AG_LINKED=$((AG_LINKED + 1))
            else
              if [ "$STATUS_ONLY" = "true" ]; then echo "  OTHER   agent:$aname -> $(readlink "$dest")"; else echo "  SKIP    agent:$aname (foreign symlink -> $(readlink "$dest"))"; fi
              AG_SKIPPED=$((AG_SKIPPED + 1))
            fi
          elif [ -e "$dest" ]; then
            if [ "$STATUS_ONLY" = "true" ]; then echo "  LOCAL   agent:$aname (non-symlink exists)"; else echo "  SKIP    agent:$aname (existing non-symlink at $dest)"; fi
            AG_SKIPPED=$((AG_SKIPPED + 1))
          elif [ "$STATUS_ONLY" = "true" ]; then
            echo "  MISSING agent:$aname"; AG_MISSING=$((AG_MISSING + 1))
          else
            echo "  ${prefix_dry}LINK    agent:$aname -> $src"
            if [ "$DRY_RUN" = "false" ]; then ln -s "$src" "$dest"; fi; AG_LINKED=$((AG_LINKED + 1))
          fi
        done
      fi
    fi
    if [ -d "$adir" ]; then
      for entry in "$adir"/*; do
        is_repo_agent_symlink "$entry" || continue; ename="$(basename "$entry")"
        AG_SEEN=1
        if [ "$UNLINK" = "true" ]; then
          echo "  ${prefix_dry}UNLINK  agent:$ename -> $(readlink "$entry")"
          if [ "$DRY_RUN" = "false" ]; then rm "$entry"; fi; AG_PRUNED=$((AG_PRUNED + 1))
        elif ! csv_contains "$DESIRED_AGENTS_CSV" "$ename"; then
          if [ "$STATUS_ONLY" = "true" ]; then
            echo "  STALE   agent:$ename -> $(readlink "$entry")"
          elif [ ! -f "$entry" ] || [ "$PRUNE" = "true" ]; then
            echo "  ${prefix_dry}PRUNE   agent:$ename -> $(readlink "$entry")"
            if [ "$DRY_RUN" = "false" ]; then rm "$entry"; fi; AG_PRUNED=$((AG_PRUNED + 1))
          fi
        fi
      done
    fi
  fi
done

echo ""
if [ "$STATUS_ONLY" = "true" ]; then
  if [ "$AG_SEEN" -gt 0 ]; then
    echo "Summary: ok=$CNT_OK missing=$CNT_MISSING other/local=$CNT_SKIPPED | agents: ok=$AG_OK missing=$AG_MISSING other/local=$AG_SKIPPED"
  else
    echo "Summary: ok=$CNT_OK missing=$CNT_MISSING other/local=$CNT_SKIPPED"
  fi
else
  if [ "$AG_SEEN" -gt 0 ]; then
    echo "Summary: linked=$CNT_LINKED ok=$CNT_OK pruned=$CNT_PRUNED skipped=$CNT_SKIPPED | agents: linked=$AG_LINKED ok=$AG_OK pruned=$AG_PRUNED skipped=$AG_SKIPPED"
  else
    echo "Summary: linked=$CNT_LINKED ok=$CNT_OK pruned=$CNT_PRUNED skipped=$CNT_SKIPPED"
  fi
fi
