"""Build jobs/finetune/train_lora.ipynb with the config and data embedded (no git clone, no token needed).

The repo is private, so Colab cannot clone it without a secret. Instead the notebook carries
config.yaml, train.jsonl and test.jsonl (gzip + base64, ~130 KB). Re-run this after
`python jobs/finetune/handcheck.py apply` so the notebook contains the hand-checked test labels.

Usage: python jobs/finetune/build_notebook.py
"""
import base64
import gzip
import json
from pathlib import Path

HERE = Path(__file__).parent
SHAPE_SRC = (HERE.parent.parent / "services/scorer/src/model.py").read_text()
SHAPE = SHAPE_SRC[SHAPE_SRC.index("SHAPE = ("):SHAPE_SRC.index("\nSTATS")]


def blob(p: Path) -> str:
    return base64.b64encode(gzip.compress(p.read_bytes(), mtime=0)).decode()


def md(s: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": s.strip().splitlines(keepends=True)}


def code(s: str) -> dict:
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
            "source": s.strip().splitlines(keepends=True)}


def main() -> None:
    data = HERE / "data"
    test_rows = [json.loads(line) for line in open(data / "test.jsonl")]
    checked = sum(bool(r.get("checked")) for r in test_rows)
    files = {"config.yaml": blob(HERE / "config.yaml"), "data/train.jsonl": blob(data / "train.jsonl"),
             "data/test.jsonl": blob(data / "test.jsonl")}
    cells = [
        md(f"""
# M10t — LoRA fine-tuning of the rubric scorer (Colab, free T4)

**Runtime → Change runtime type → T4 GPU, then Runtime → Run all.** No token or upload needed: the config and
data are embedded (built by `jobs/finetune/build_notebook.py`). Test labels embedded: **{checked}/60 hand-checked**.

Trains Qwen2.5-1.5B-Instruct (QLoRA, Unsloth) on 240 rows (split by idea). At the end it downloads
`preds_finetuned.jsonl`, `preds_base.jsonl` and the GGUF. Weights are never committed (release asset).
"""),
        code("""
# One install cell. Unsloth and its stack first, then pin protobuf back into the range Colab's Google packages need.
!pip install -q -U unsloth unsloth_zoo transformers trl peft accelerate bitsandbytes pyyaml
!pip install -q "protobuf>=5.29.1,<7"
"""),
        code("""
# Clean clone on every run. The repo is private: add a GH_TOKEN secret (key icon) to clone; without it the
# embedded copy of the data below is used.
%cd /content
!rm -rf repo
try:
    from google.colab import userdata
    _tok = userdata.get('GH_TOKEN')
except Exception:
    _tok = ''
_url = f'https://x-access-token:{_tok}@github.com/Honey822438/idea-go-nogo.git' if _tok else 'https://github.com/Honey822438/idea-go-nogo.git'
!git clone -q {_url} repo || echo "clone failed - using the embedded data"
del _tok, _url
import os
os.makedirs('repo/jobs/finetune', exist_ok=True)
%cd /content/repo/jobs/finetune
"""),
        code("import base64, gzip, os\nFILES = " + json.dumps(files, indent=0) + """
for name, b in FILES.items():   # embedded fallback: only written when the clone did not provide the file
    if os.path.exists(name):
        continue
    os.makedirs(os.path.dirname(name) or '.', exist_ok=True)
    open(name, 'wb').write(gzip.decompress(base64.b64decode(b)))
print({n: os.path.getsize(n) for n in FILES})
"""),
        code("""
import json, random, yaml
cfg = yaml.safe_load(open('config.yaml'))
rows = [json.loads(l) for l in open(cfg['data']['train'])]
ideas = sorted({r['idea_id'] for r in rows}); random.Random(cfg['train']['seed']).shuffle(ideas)
val_ideas = set(ideas[:max(1, int(len(ideas)*cfg['validation']['share_of_train_ideas']))])
train = [r for r in rows if r['idea_id'] not in val_ideas]; val = [r for r in rows if r['idea_id'] in val_ideas]
print(len(train), 'train rows,', len(val), 'val rows (split by idea)')
"""),
        code("""
from unsloth import FastLanguageModel, is_bfloat16_supported
model, tok = FastLanguageModel.from_pretrained(cfg['base_model'], max_seq_length=cfg['max_seq_length'], load_in_4bit=True)
L = cfg['lora']
model = FastLanguageModel.get_peft_model(model, r=L['r'], lora_alpha=L['alpha'], lora_dropout=L['dropout'],
    target_modules=L['target_modules'], use_gradient_checkpointing='unsloth', random_state=cfg['train']['seed'])
"""),
        code("""
from datasets import Dataset
fmt = lambda r: {'text': tok.apply_chat_template(r['messages'], tokenize=False)}
dtrain = Dataset.from_list(train).map(fmt, remove_columns=list(train[0])); dval = Dataset.from_list(val).map(fmt, remove_columns=list(val[0]))
"""),
        code("""
import inspect
from trl import SFTTrainer, SFTConfig
T = cfg['train']
args = dict(dataset_text_field='text', num_train_epochs=T['epochs'], learning_rate=T['lr'],
    per_device_train_batch_size=T['batch_size'], gradient_accumulation_steps=T['grad_accum'], warmup_ratio=T['warmup_ratio'],
    weight_decay=T['weight_decay'], eval_strategy='epoch', logging_steps=5, seed=T['seed'], output_dir='out',
    report_to='none', fp16=not is_bfloat16_supported(), bf16=is_bfloat16_supported())
cfg_params = inspect.signature(SFTConfig).parameters      # trl renamed max_seq_length -> max_length
args['max_length' if 'max_length' in cfg_params else 'max_seq_length'] = cfg['max_seq_length']
tr_params = inspect.signature(SFTTrainer).parameters     # and tokenizer -> processing_class
tk = {'processing_class': tok} if 'processing_class' in tr_params else {'tokenizer': tok}
trainer = SFTTrainer(model=model, train_dataset=dtrain, eval_dataset=dval, args=SFTConfig(**args), **tk)
stats = trainer.train(); print(stats)
print([l for l in trainer.state.log_history if 'eval_loss' in l])  # record in the report
"""),
        md("## Predict on the test set (fine-tuned, then base)"),
        code("""
import time, torch
FastLanguageModel.for_inference(model)
test = [json.loads(l) for l in open(cfg['data']['test'])]
# Zero-shot base model gets the output shape spelled out (same as M10 hosted fallback); the fine-tuned model sees the training prompt.
""" + SHAPE + """
def predict(m, t, name, shape=False):
    with open(f'preds_{name}.jsonl', 'w') as f:
        for r in test:
            msgs = [dict(r['messages'][0], content=r['messages'][0]['content'] + (SHAPE if shape else '')), r['messages'][1]]
            enc = t.apply_chat_template(msgs, add_generation_prompt=True, return_tensors='pt', return_dict=True).to('cuda')
            t0 = time.time()
            with torch.no_grad():
                out = m.generate(**enc, max_new_tokens=300, do_sample=False)
            txt = t.decode(out[0][enc['input_ids'].shape[1]:], skip_special_tokens=True)
            f.write(json.dumps({'idea_id': r['idea_id'], 'dimension': r['dimension'], 'output': txt,
                                'latency_ms': (time.time()-t0)*1000}) + '\\n')
    print(name, 'done')
predict(model, tok, 'finetuned')
"""),
        code("""
# Base model predictions for the comparison table
base, btok = FastLanguageModel.from_pretrained(cfg['base_model'], max_seq_length=cfg['max_seq_length'], load_in_4bit=True)
FastLanguageModel.for_inference(base)
predict(base, btok, 'base', shape=True)
"""),
        code("""
# Download the predictions first, in their own cell, so they are safe even if the export runs out of memory.
from google.colab import files
files.download('preds_finetuned.jsonl'); files.download('preds_base.jsonl')
"""),
        code("""
# Export the fine-tuned model as GGUF q4_k_m for llama.cpp (M10). Never commit it: publish it as a release asset.
model.save_pretrained_gguf('scorer-gguf', tok, quantization_method=cfg['export']['gguf'])
import glob; print(glob.glob('scorer-gguf*') + glob.glob('scorer-gguf/*') + glob.glob('*.gguf'))
"""),
        code("""
from google.colab import files
import glob
for g in glob.glob('scorer-gguf*/*.gguf') + glob.glob('*.gguf'):
    print('downloading', g); files.download(g)   # ~1 GB
"""),
    ]
    nb = {"cells": cells, "metadata": {"accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
                                       "kernelspec": {"name": "python3", "display_name": "Python 3"}},
          "nbformat": 4, "nbformat_minor": 0}
    out = HERE / "train_lora.ipynb"
    out.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {out} ({out.stat().st_size // 1024} KB, {checked}/60 test rows hand-checked)")


if __name__ == "__main__":
    main()
