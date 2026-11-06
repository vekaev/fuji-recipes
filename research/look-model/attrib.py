# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow", "tifffile", "torch", "scikit-image"]
# ///
"""What costs the most? The encoder's answers on val with the truth swapped in for one group of settings; score.py
--predictions then tells how much each group would save. A diagnostic: nothing here feeds a model.

uv run research/look-model/attrib.py <encoder[,encoder]> <out folder>
"""
import glob, json, os, sys
import torch
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from common import DATA
import encoder as enc_mod
import predict

GROUPS = {"wb": ["wb", "wb_kelvin", "wb_red", "wb_blue"], "film": ["film"], "tone": ["highlight", "shadow"],
          "rest": ["dynamic_range", "color", "clarity", "color_chrome", "color_chrome_fx_blue", "mono_warm_cool", "mono_magenta_green"]}

models = predict.load_models(sys.argv[1]); out = sys.argv[2]
os.makedirs(out, exist_ok=True)
truth = {c["id"]: c["recipe"] for c in json.load(open(f"{DATA}/cases-val.json"))}
preds = {}
for d in sorted(glob.glob(f"{DATA}/packages/val-*")):
    refs = torch.tensor(predict.load_refs(d))[None].to(predict.dev)
    logits, reg = predict.answer(models, refs)
    preds[os.path.basename(d)] = enc_mod.decode(logits, reg[0].cpu().numpy())
json.dump(preds, open(f"{out}/none.json", "w"))
for g, keys in GROUPS.items():
    v = {}
    for i, p in preds.items():
        s = dict(p)
        for k in keys: s[k] = truth[i].get(k)
        v[i] = common.finish(s)
    json.dump(v, open(f"{out}/{g}.json", "w"))
print("wrote", out)
