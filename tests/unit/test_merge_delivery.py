"""Run the metadata-only delivery step with fake GitHub responses and no credentials."""

import os
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/auto-merge-delivery.yml"
pytestmark = pytest.mark.skipif(
    os.name == "nt" or not shutil.which("jq") or not shutil.which("bash"),
    reason="The delivery job runs on a Linux runner with Bash and jq",
)

# Record calls in the temporary directory because command substitutions run in subshells.
FIXTURE = r"""
sleep() { :; }
gh() {
  local response
  case "$*" in
    *'/commits/'*)
      if [[ "$SCENARIO" == branch ]]; then echo '[]'; return; fi
      if [[ "$SCENARIO" == delayed && ! -f indexed ]]; then
        touch indexed; echo '[]'; return
      fi
      echo "[$MATCH]" ;;
    *'-f state=all'*)
      if [[ "$SCENARIO" == branch ]]; then echo "[$MATCH]"; else echo '[]'; fi ;;
    *'/pulls/8')
      response="$MATCH"
      if [[ "$SCENARIO" == delayed && ! -f merged ]]; then
        touch merged
        jq '.state="closed" | .merged=false | .merged_by=null' <<< "$response"
        return
      fi
      case "$SCENARIO" in
        human) jq '.merged_by.login="writer"' <<< "$response" ;;
        changed) jq '.head.sha="another-commit"' <<< "$response" ;;
        draft) jq '.draft=true' <<< "$response" ;;
        fork) jq '.head.repo.id=2' <<< "$response" ;;
        held) jq '.merged=false | .state="open" | .auto_merge=null' <<< "$response" ;;
        *) echo "$response" ;;
      esac ;;
    *'/runs?'*)
      if [[ "$SCENARIO" == duplicate ]]; then
        echo '{"workflow_runs":[{"event":"workflow_dispatch"}]}'
      else echo '{"workflow_runs":[]}'; fi ;;
    *'/git/ref/heads/main'*)
      if [[ "$SCENARIO" == advanced ]]; then echo newer; else echo "$MERGE"; fi ;;
    *'/dispatches'*)
      [[ "$*" == "api --method POST repos/team/lara/actions/workflows/portable-build.yml/dispatches -f ref=main" ]]
      echo main >> dispatched ;;
    *) echo "Unexpected request $*" >&2; exit 1 ;;
  esac
}
MATCH=$(jq -n '{number:8,head:{ref:"dev/demo",sha:env.HEAD_SHA,repo:{id:1}},base:{ref:"main",repo:{id:1}},
  draft:false,state:"closed",merged:true,merged_by:{login:"github-actions[bot]"},merge_commit_sha:env.MERGE}')
"""


@pytest.mark.parametrize(
    "scenario",
    [
        "delayed",
        "branch",
        "hint",
        "human",
        "changed",
        "draft",
        "fork",
        "held",
        "duplicate",
        "advanced",
    ],
)
def test_dispatch_only_for_current_unserved_bot_merge(tmp_path, scenario):
    script = textwrap.dedent(WORKFLOW.read_text().split("        run: |\n", 1)[1])
    subprocess.run(
        ["bash", "-c", FIXTURE + script],
        cwd=tmp_path,
        check=True,
        env={
            "PATH": os.environ["PATH"],
            "GITHUB_REPOSITORY": "team/lara",
            "GITHUB_REPOSITORY_OWNER": "team",
            "GITHUB_STEP_SUMMARY": "summary",
            "SCENARIO": scenario,
            "HEAD_SHA": "a" * 40,
            "HEAD_BRANCH": "dev/demo",
            "MERGE": "b" * 40,
            "SOURCE": "Portable CI and delivery",
            "PR_HINT": "8" if scenario == "hint" else "",
        },
    )
    marker = tmp_path / "dispatched"
    if scenario in ("delayed", "branch", "hint"):
        assert marker.read_text() == "main\n"
    else:
        assert not marker.exists()
