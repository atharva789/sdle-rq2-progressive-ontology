#!/usr/bin/env bash
# recon_commands.sh: STRICTLY READ-ONLY recon for CWRU Pioneer (user axg1395, account rxf131).
# Run from the OnDemand "Clusters > pioneer Shell Access" shell, by hand or by copy-paste, section by section.
#
# Guarantees:
#  - No file writes. Nothing is redirected to disk; output goes to the terminal only. Copy it back from there.
#  - No installs. No `module load/save/purge`. No sbatch/srun/salloc. No scancel. No scontrol verbs other than `show`.
#    No sacctmgr verbs other than `show`.
#  - Every command is wrapped in `timeout` so a hung filesystem or slurmctld can't wedge the shell.
#    (The OOD shell drops after ~5 min idle / 1 h total by default.)
#  - Light on the login node: one-shot queries, no loops, no `watch`.
# Caveat: `module avail/spider` MAY write an Lmod spider cache into $HOME if the system cache is slow
#   (LMOD_SHORT_TIME, https://lmod.readthedocs.io/en/latest/090_configuring_lmod.html). That is why section 9
#   is opt-in: set RUN_MODULE_QUERIES=1 only if Atharva accepts that risk.
# Do NOT `source` this file. Run it with `bash recon_commands.sh`, or paste sections one at a time.

set -u
T="timeout 60"
U=axg1395
A=rxf131
ALLOWED=/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395
hr(){ printf '\n===== %s =====\n' "$*"; }

hr "0. Identity / where am I (expect a login node, NOT a compute node)"
$T hostname; $T id; date; echo "SHELL=$SHELL HOME=$HOME"

hr "1. Partitions overview (partition, avail, timelimit, nodes, state, cpus, mem MB, features, gres)"
$T sinfo -o "%12P %5a %12l %6D %8t %5c %9m %30f %20G"
$T sinfo -s

hr "1b. gpu partition node-level detail incl. GPUs in use"
$T sinfo -N -p gpu -O "NodeHost:12,Features:22,Gres:22,GresUsed:28,CPUsState:16,Memory:10,AllocMem:10,StateLong:12"

hr "1c. batch partition CPU features (for the client session)"
$T sinfo -p batch -o "%30f %6D %5c %9m %12l %8t"

hr "1d. Down/drained nodes and reasons"
$T sinfo -R -p gpu

hr "2. Partition definitions (MaxTime, DefaultTime, DefMemPerCPU, QOS, AllowAccounts)"
$T scontrol show partition gpu
$T scontrol show partition batch
$T scontrol show partition   # all of them, read-only

hr "3. gpu2v100 / gpu4v100 node details (Gres, RealMemory, AvailableFeatures, State)"
for n in gput057 gput058 gput059 gput060 gput061 gput062 gput053; do $T scontrol show node "$n"; done

hr "4. My associations, limits, QOS"
$T sacctmgr -n -P show assoc user=$U format=Cluster,Account,User,Partition,Share,GrpTRES,MaxTRES,MaxTRESPU,MaxJobs,MaxSubmit,MaxWall,QOS,DefaultQOS
$T sacctmgr -n -P show assoc account=$A format=Cluster,Account,User,Partition,Share,GrpTRES,MaxTRES,MaxJobs,MaxWall,QOS
$T sacctmgr -n -P show qos format=Name,Priority,MaxWall,MaxTRES,MaxTRESPU,MaxJobsPU,MaxSubmitPU,GrpTRES,Flags
$T sacctmgr -n -P show user $U withassoc format=User,DefaultAccount,Account,QOS

hr "5. Fair-share and priority"
$T sshare -l -U -u $U
$T sshare -A $A
$T sprio -l -u $U 2>/dev/null || echo "(no pending jobs)"
$T sprio -w

hr "6. Queue load per partition (counts only, then top users on gpu)"
for p in gpu batch; do
  r=$($T squeue -h -p $p -t R | wc -l); q=$($T squeue -h -p $p -t PD | wc -l)
  echo "partition=$p running=$r pending=$q"
done
$T squeue -h -p gpu -o "%u" | sort | uniq -c | sort -rn | head -10
echo "-- gpu2v100/gpu4v100 jobs right now:"
$T squeue -h -p gpu -o "%.10i %.9u %.2t %.10M %.10l %.6D %b %f %N" | grep -E "v100" || true
$T scontrol show reservation

hr "7. MY jobs (must be empty before any launch); recent history"
$T squeue --me -o "%.10i %.9P %.30j %.2t %.10M %.10l %.6D %S %e %R"
$T sacct -X -u $U -S now-7days -o JobID,JobName%30,Partition,Account,AllocTRES%40,State,Elapsed,Timelimit,ExitCode

hr "8. Allowed dir: filesystem, mount, quota (read-only)"
$T readlink -f "$ALLOWED"
$T ls -ld "$ALLOWED" "$(dirname "$ALLOWED")"
$T df -hT "$ALLOWED"
$T df -hT "$HOME"
$T du -sh --si "$ALLOWED" 2>/dev/null
for q in "q $A" "quotagrp $A" "quotagrp2 $A" "quotavstor $A" "quotavstor CSE_MSE_RXF131" "quota -s" "panfs_quota -G /home"; do
  echo "--- $q"; $T $q 2>&1 | head -40
done
command -v lfs >/dev/null && $T lfs quota -h -u $U "$ALLOWED"
command -v beegfs-ctl >/dev/null && $T beegfs-ctl --getquota --uid $U
command -v mmlsquota >/dev/null && $T mmlsquota --block-size auto
# Existing app-owned state in $HOME (list only):
$T ls -ld ~/ondemand ~/ondemand/data/sys/dashboard/batch_connect/* ~/.ood ~/.ollama ~/.config/code-server ~/.local/share/code-server ~/.config/lmod ~/.cache 2>&1
$T du -sh --si ~/.ollama ~/.cache 2>/dev/null

hr "9. Modules (opt-in; see caveat at top)"
if [ "${RUN_MODULE_QUERIES:-0}" = 1 ]; then
  # `module` is a shell function, so it can't be wrapped by `timeout`.
  module -t avail 2>&1 | head -200
  module spider ollama 2>&1
  module spider code-server 2>&1
  module spider python 2>&1 | head -40
else echo "skipped (set RUN_MODULE_QUERIES=1)"; fi

hr "10. OOD app definitions (read-only listing/cat if readable)"
$T ls -la /var/www/ood/apps/sys 2>&1
$T ls -la /var/www/ood/apps/usr/$A 2>&1
for app in ollama codeserver; do
  d=/var/www/ood/apps/usr/$A/gateway/$app
  [ -d "$d" ] || d=$(readlink -f /var/www/ood/apps/usr/$A/*/$app 2>/dev/null | head -1)
  echo "--- $app at: $d"
  [ -n "$d" ] && $T find "$d" -maxdepth 2 -type f \( -name '*.yml*' -o -name '*.erb' -o -name '*.sh' -o -name '*.md' \) -print -exec cat {} \; 2>&1 | head -400
done
$T ls -la /var/www/ood/apps/sys/codeserver 2>&1 && $T cat /var/www/ood/apps/sys/codeserver/submit.yml.erb /var/www/ood/apps/sys/codeserver/template/script.sh.erb 2>&1 | head -200
# Look for OLLAMA_MODELS / OLLAMA_HOST / port / bind defaults in the shared app:
$T grep -rnE "OLLAMA_|11434|0\.0\.0\.0|find_port|timeout|singularity|apptainer|\.sif|XDG_|HOME" /var/www/ood/apps/usr/$A/ 2>/dev/null | head -80

hr "11. OOD site config hints (cancel button, shell timeouts), read-only if readable"
$T grep -rhE "cancel_session_enabled|bc_clean_old_dirs|user_settings_file" /etc/ood/config/ondemand.d/ 2>/dev/null
$T cat /etc/ood/config/apps/shell/env 2>/dev/null

hr "12. Previous OOD session logs (mine; read-only)"
$T ls -lt ~/ondemand/data/sys/dashboard/batch_connect/usr/$A/ollama/output/ 2>&1 | head
latest=$(ls -td ~/ondemand/data/sys/dashboard/batch_connect/usr/$A/ollama/output/*/ 2>/dev/null | head -1)
[ -n "$latest" ] && { echo "--- $latest"; $T ls -la "$latest"; $T tail -n 80 "$latest/output.log"; }
$T sacct -j 4241988 -o JobID,JobName%30,Partition,AllocTRES%50,State,Elapsed,MaxRSS,ReqMem,ExitCode

hr "13. Outbound network from LOGIN node (HEAD request only, 10s, no download)"
$T curl -sS -I --max-time 10 https://registry.ollama.ai/v2/ 2>&1 | head -3
echo "(Compute-node internet must be checked inside a session: same HEAD command.)"

hr "DONE: nothing was written, submitted, loaded or cancelled."
