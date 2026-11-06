#!/bin/bash
# The owner's Codex allowance ran out on 2026-11-06 (until Dec 5): don't run this before then.
# One council round's outside reviewer: code, notes and scores go to OpenAI through the owner's Codex login. No photos,
# no renders, no holdout. Usage: council.sh <round>   -> writes council/round-N-openai.md in the data folder.
D=~/Library/Caches/FujiRecipes/look-model; R=~/Documents/dev/fuji-recipes/research/look-model; N=$1
P=$(mktemp -d); mkdir -p $P/data $D/council
cp $R/*.py $R/*.md $R/*.swift $R/results.tsv $P/
for f in cases-val.json cases-val2.json scores.jsonl scores2.jsonl train-status.txt library-split.json scenes.json lib.sh; do [ -f $D/$f ] && cp $D/$f $P/data/; done
head -200 $D/train-jobs.jsonl > $P/data/train-jobs-sample.jsonl
cd $P && codex exec -m gpt-5.6-terra -s read-only --skip-git-repo-check -C $P -c model_reasoning_effort="high" "$(cat $R/council-brief.md)

Round $N. COUNCIL.md is the ledger of earlier findings and what happened to them: don't repeat a closed finding without new evidence, and check that the fixes it claims are really there. The code and text data are in this folder. Photos and renders aren't included. Read only inside this folder." > $D/council/round-$N-openai.md 2> $D/council/round-$N-openai.err
echo "exit $?"; rm -rf $P
