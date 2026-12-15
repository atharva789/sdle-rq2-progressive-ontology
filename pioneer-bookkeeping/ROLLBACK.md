# Rollback: Ollama 0.40.22 in user space on Pioneer

This is a possible way to undo everything recorded in [OLLAMA_USERSPACE_SETUP.md](OLLAMA_USERSPACE_SETUP.md).
Nothing here has been run. Run it only if Atharva asks for it.

Rules for every step:

- Touch only `/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395` (the allowed folder, which resolves to
  `/mnt/vstor/CSE_MSE_RXF131/cradle-members/mds3/axg1395`).
- Paste the guard below first in each shell. The commands after it use `$BASE` and `$MODELS`, which are absolute paths
  inside the allowed folder.
- Steps marked **[job]** must run inside a SLURM job shell (an OnDemand session), on the node where the server runs.
  Steps marked **[any shell]** only read or delete files in the allowed folder.
- Copy outputs from results folders off Pioneer before deleting anything, if they are wanted.

## Do NOT touch

- The Gemma 3 models and `mistral-small3.2:24b` (the judge) in `ollama-models/`.
- Any blob in `ollama-models/blobs/` by hand (see step 1 for why).
- `~/.ollama` and the `~/.ollama/models` symlink.
- Any other folder in the allowed folder (`sdle-rq2/results`, `sdle-rq2/ontology`, and so on), and untracked files in
  the checkout such as `interpretability.ipynb` and `results/pilot1/`.
- Anything outside the allowed folder. No `sudo`, no modules, no dotfiles.

## Guard used below

Paste this first in the shell. It changes directory to the checkout and stops unless the resolved path is the
allowed folder's `sdle-rq2`:

```bash
ALLOWED_DIR=/home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395
BASE="$ALLOWED_DIR/sdle-rq2"
MODELS="$ALLOWED_DIR/ollama-models"
cd "$BASE" && case "$(pwd -P)" in
  /home/axg1395/CSE_MSE_RXF131/cradle-members/mds3/axg1395/sdle-rq2|/mnt/vstor/CSE_MSE_RXF131/cradle-members/mds3/axg1395/sdle-rq2) echo "OK: $(pwd -P)" ;;
  *) echo "STOP: unexpected directory $(pwd -P)"; exit 2 ;;
esac
```

If the guard prints `STOP`, do not continue.

## Step 0. Record the state before changing anything [any shell]

```bash
df -h "$ALLOWED_DIR"
du -sh "$BASE"/ollama-bin "$BASE"/ollama-home "$BASE"/run "$BASE"/logs "$BASE"/tmp "$BASE"/cache "$BASE"/downloads "$MODELS" 2>&1
ls -la "$BASE" "$BASE"/run "$BASE"/ollama-home "$BASE"/ollama-home/.ollama 2>&1
ls -la "$MODELS" "$MODELS"/manifests "$MODELS"/manifests-v2 2>&1
find "$MODELS"/manifests "$MODELS"/manifests-v2 -type f 2>/dev/null
ls -la "$MODELS"/blobs | grep -- '-partial' ; du -sh "$MODELS"/blobs
ps -u axg1395 -o pid,ppid,etime,cmd | grep -i [o]llama
```

Keep this output. It shows which models were present before, and it is the reference for the check at the end.

## Step 1. Remove only the Gemma 4 models, while the server can still run [job]

Do this **before** deleting `ollama-bin/`, because it needs the user-space binary, and **with the server running**,
because `ollama rm` is a client command that talks to the server.

The safest route is `ollama rm`. Ollama stores each model as a manifest that lists blobs (layers) by content hash,
and blobs can be shared between models. Deleting blob files by hand can remove a blob that another model still needs,
which would break the Gemma 3 models or the judge. `ollama rm` removes the named model's manifest and only deletes
blobs that no remaining manifest references.

1a. Check whether our server is running:

```bash
echo "SLURM_JOB_ID=${SLURM_JOB_ID:-none}"
cat "$BASE"/run/*.pid 2>/dev/null
ps -u axg1395 -o pid,etime,cmd | grep -i [o]llama
```

1b. If it is not running, start it again in this job with the same script (loopback only, `OLLAMA_NOPRUNE=1`):

```bash
[ -n "${SLURM_JOB_ID:-}" ] && bash "$BASE"/hpc/gemma4/serve_ollama_userspace.sh
```

1c. Point the client at our server, then list the models:

```bash
source "$BASE"/run/ollama-"$SLURM_JOB_ID".env && echo "$OLLAMA_URL"
curl -sf "$OLLAMA_URL/api/version"; echo
HOME="$BASE"/ollama-home "$BASE"/ollama-bin/bin/ollama list
```

`source` only sets `OLLAMA_HOST` and `OLLAMA_URL` in this shell. Check that the version printed is 0.40.22, which
confirms this is our server and not the shared 0.13.5 app.

1d. Remove only the two Gemma 4 tags that are listed:

```bash
HOME="$BASE"/ollama-home "$BASE"/ollama-bin/bin/ollama rm gemma4:e2b-it-qat gemma4:26b-a4b-it-qat
HOME="$BASE"/ollama-home "$BASE"/ollama-bin/bin/ollama list
```

The list afterwards must still show every Gemma 3 model and `mistral-small3.2:24b` from step 0.

1e. If a pull was interrupted, the list may not show the Gemma 4 tag, but partial download files
(`sha256-...-partial*`) may remain in `ollama-models/blobs/`. Compare with the step 0 listing. Do not delete
partial files by hand without checking with Atharva first, since they cannot be matched to a model by name alone.

Note on `OLLAMA_NOPRUNE=1`: it stops Ollama from pruning unused blobs on its own. If, after `ollama rm`, the size of
`ollama-models/blobs` has not dropped by roughly the size of the Gemma 4 models, some Gemma 4 blobs may have been left
behind. Report that and ask Atharva before removing anything; do not clean up blobs by hand.

## Step 2. Stop the server [job]

Option A, the stop script, in the same job that started the server (it uses `run/ollama-$SLURM_JOB_ID.pid`):

```bash
[ -n "${SLURM_JOB_ID:-}" ] && bash "$BASE"/hpc/gemma4/stop_ollama_userspace.sh
```

Option B, if the pid file belongs to another job (for example the server from job 4424188), check the pid first and
stop it only if it is an `ollama` process owned by `axg1395` running our binary:

```bash
for pf in "$BASE"/run/ollama-*.pid; do
  [ -f "$pf" ] || continue
  PID=$(cat "$pf")
  echo "$pf -> $PID"; ps -o pid,user,cmd -p "$PID"
  CMD=$(tr '\0' ' ' < /proc/"$PID"/cmdline 2>/dev/null)
  case "$CMD" in "$ALLOWED_DIR"/sdle-rq2/ollama-bin/bin/ollama\ serve*|/mnt/vstor/CSE_MSE_RXF131/cradle-members/mds3/axg1395/sdle-rq2/ollama-bin/bin/ollama\ serve*) OURS=1 ;; *) OURS=0 ;; esac
  if [ "$(ps -o user= -p "$PID" | tr -d ' ')" = axg1395 ] && [ "$OURS" = 1 ]; then
    kill "$PID"; sleep 3; kill -0 "$PID" 2>/dev/null && kill -9 "$PID"; echo "stopped $PID"
  else
    echo "not our running ollama serve; leaving it alone"
  fi
done
```

Option C: when the SLURM job that started the server ends (or is cancelled), the server process ends with it.
Cancelling a session is done from OnDemand or with `scancel <jobid>` for one's own job; cancel only jobs started for this work.

Check:

```bash
ps -u axg1395 -o pid,etime,cmd | grep -i [o]llama
```

This should print nothing for `sdle-rq2/ollama-bin/bin/ollama`. A server from the shared OnDemand Ollama app, if one
is running for this user, is not ours and must be left alone.

## Step 3. Delete the files the setup created [any shell, after step 2]

Run the guard at the top again first. Then list exactly what will be deleted:

```bash
ls -ld "$BASE"/ollama-bin "$BASE"/ollama-home "$BASE"/run "$BASE"/tmp "$BASE"/cache "$BASE"/downloads "$BASE"/logs 2>&1
du -sh "$BASE"/ollama-bin "$BASE"/ollama-home "$BASE"/run "$BASE"/tmp "$BASE"/cache "$BASE"/downloads "$BASE"/logs 2>&1
```

Delete only these:

```bash
rm -rf -- "$BASE"/ollama-bin "$BASE"/ollama-home "$BASE"/run "$BASE"/tmp "$BASE"/cache "$BASE"/downloads
```

`logs/` is optional. Keeping it preserves the record of what the server did:

```bash
# optional:  rm -rf -- "$BASE"/logs
```

Each path is written out in full, so a typo cannot turn into deleting a parent folder.

## Step 4. Verify [any shell]

```bash
ls -la "$BASE"
ls -ld "$BASE"/ollama-bin "$BASE"/ollama-home "$BASE"/run "$BASE"/tmp "$BASE"/cache "$BASE"/downloads 2>&1   # expect "No such file"
du -sh "$BASE" "$MODELS"
ls -la "$MODELS"/blobs | grep -- '-partial'
find "$MODELS"/manifests "$MODELS"/manifests-v2 -type f 2>/dev/null
df -h "$ALLOWED_DIR"
ps -u axg1395 -o pid,etime,cmd | grep -i [o]llama
readlink -f ~/.ollama/models      # read-only; must still point into the allowed folder's ollama-models
```

Expected: the setup folders are gone; the model list matches step 0 minus the two Gemma 4 tags; free space is back to
roughly the step 0 value plus about 22.6 GB (2.6 GB binary plus up to about 20 GB of models); no `ollama` process from
`sdle-rq2/ollama-bin` is running.

## Step 5 (optional). Revert the repository-side change

Commit `f69538f` changed only the path guard in `hpc/gemma4/common.sh`, so that it accepts the resolved `/mnt/vstor`
target of the allowed folder. It changed nothing on Pioneer by itself.

```bash
git revert f69538f
```

Caveat: reverting it brings back the guard that refused to run on Pioneer, so every `hpc/gemma4/` script would refuse
again there. If the scripts are still needed, keep `f69538f`.

## Order, in short

1. Record the state (step 0).
2. Remove the two Gemma 4 models with `ollama rm`, server running (step 1).
3. Stop the server (step 2).
4. Delete `ollama-bin`, `ollama-home`, `run`, `tmp`, `cache`, `downloads` (and `logs` if wanted) (step 3).
5. Verify (step 4). Optionally revert `f69538f` (step 5).
