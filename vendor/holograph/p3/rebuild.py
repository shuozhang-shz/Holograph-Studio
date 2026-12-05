"""P3 rebuild for the user from their homework (GPU):

  own glyphs   Chinese characters harvested from the homework (p3.homework, cleaned by two
               recognisers) plus the sheet's; on the page a character the user has written is
               always drawn from their own samples (light warp, p2.page.Source "own_cjk").
               Only confident samples are used directly: first recogniser p >= --direct-p, or
               both recognisers agree with p2 >= --direct-p2. Letters and digits from the
               homework are added the same way, except shapes that cannot be told apart
               (0/o, 1/l/I, upper/lower case of c k o p s u v w x z).
  fine-tune    SDT Chinese on every cleaned Chinese sample (homework + sheet), test = the sheet's
               held-out lines; the checkpoint with the lowest test pen loss is kept.
  generate     every other character the pages need, with the fine-tuned model, recogniser-filtered.

  FN_SDT=... python -m p3.rebuild --user me      # -> data/p3/gen.pkl[me] (cjk, en, own_warp, own_cjk, ...)
"""
import argparse
import copy
import json
import os
import pickle

import numpy as np
import torch

from bench.b1_cross import EN, SDT, render
from bench.b2_consistency import reliable
from p2.generate import ZH_CONTENT, filter_variants, load_sdt, run
from p2.page import warp
from p3.finetune import jitter, pen_loss, sdt_step_frac, to_seq
from p3.generate import guarded_pool, wanted_chars

AMBIG = set("0oO1lI|") | set("cCkKpPsSuUvVwWxXzZ")


def is_cjk(c):
    return "一" <= c <= "鿿"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="me")
    ap.add_argument("--hw", default="data/p3/me/hw_chars_clean.pkl")
    ap.add_argument("--direct-p", type=float, default=0.9)
    ap.add_argument("--direct-p2", type=float, default=0.8)
    ap.add_argument("--steps", type=int, default=1500)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--batch", type=int, default=24)
    ap.add_argument("--variants", type=int, default=6)
    ap.add_argument("--recog", default="runs/b2/recog.pt")
    args = ap.parse_args()
    dev = "cuda"
    users = pickle.load(open("data/p3/users.pkl", "rb"))
    gen = pickle.load(open("data/p3/gen.pkl", "rb"))
    u = users[args.user]
    hw = pickle.load(open(args.hw, "rb"))
    zh_content = pickle.load(open(ZH_CONTENT, "rb"))

    # ---- own glyphs
    own_cjk, own_alnum, train = {}, {}, []
    for c, s in u["kit_zh"]:
        own_cjk.setdefault(c, []).append(s)
    for r in u["kit_rows"]:
        if r["kind"] == "cjk" and reliable(r):
            own_cjk.setdefault(r["ch"], []).append(r["stroke_list"])
    for c, v in hw.items():
        for g in v:
            direct = g["p"] >= args.direct_p or g.get("p2", 0) >= args.direct_p2
            if is_cjk(c):
                train.append((c, g["strokes"]))
                if direct:
                    own_cjk.setdefault(c, []).append(g["strokes"])
            elif c.isascii() and c.isalnum() and c not in AMBIG and direct and g.get("p2", 1.0) >= 0.5:
                own_alnum.setdefault(c, []).append(g["strokes"])
    train += [(c, s) for c, s in u["kit_zh"]] + [(r["ch"], r["stroke_list"]) for r in u["kit_rows"]
                                                  if r["kind"] == "cjk" and reliable(r)]
    train = [(c, s) for c, s in train if c in zh_content]
    test = [(r["ch"], r["stroke_list"]) for r in u["held_rows"] if r["kind"] == "cjk" and reliable(r) and r["ch"] in zh_content]
    print(f"own Chinese: {len(own_cjk)} distinct, {sum(map(len, own_cjk.values()))} samples; own letters/digits: "
          f"{len(own_alnum)} classes; fine-tune train {len(train)}, test {len(test)}", flush=True)

    # ---- fine-tune
    step_frac = sdt_step_frac(gen[args.user]["cjk"])
    rng = np.random.default_rng(0)
    model = load_sdt("configs/CHINESE_CASIA.yml", os.path.join(SDT, "model_zoo/Chinese/checkpoint-iter199999.pth"))
    style15 = torch.tensor(u["zh_style"][:, None] / 255.0, dtype=torch.float32, device=dev)

    def style_pair():
        return torch.cat([style15, style15[torch.randperm(15, device=dev)]], 0)[None]
    for p in model.parameters():
        p.requires_grad = False
    params = [p for m in (model.wri_decoder, model.gly_decoder, model.SeqtoEmb, model.EmbtoSeq) for p in m.parameters()]
    for p in params:
        p.requires_grad = True
    opt = torch.optim.Adam(params, lr=args.lr)
    cont = lambda cs: torch.stack([torch.tensor(zh_content[c][None] / 255.0, dtype=torch.float32) for c in cs]).to(dev)
    test_seqs = [to_seq(s, step_frac) for _, s in test]

    def test_loss():
        model.eval()
        with torch.no_grad():
            return float(pen_loss(model, style_pair(), test_seqs, cont([c for c, _ in test]), dev))
    best, best_state, curve = test_loss(), copy.deepcopy(model.state_dict()), []
    print(f"step 0 test {best:.3f}", flush=True)
    for step in range(1, args.steps + 1):
        model.train()
        for mod in (model.Feat_Encoder, model.content_encoder, model.base_encoder):
            mod.eval()
        idx = rng.choice(len(train), args.batch, replace=False)
        seqs = [to_seq(jitter(train[i][1], rng), step_frac) for i in idx]
        loss = pen_loss(model, style_pair(), seqs, cont([train[i][0] for i in idx]), dev)
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        opt.step()
        if step % 100 == 0:
            tl = test_loss()
            curve.append([step, float(loss.detach()), tl])
            print(f"step {step} train {float(loss.detach()):.3f} test {tl:.3f}", flush=True)
            if tl < best:
                best, best_state = tl, copy.deepcopy(model.state_dict())
    model.load_state_dict(best_state)
    model.eval()
    torch.save({k: v.cpu() for k, v in best_state.items()}, f"runs/p3/sdt_ft_hw_{args.user}.pt")
    json.dump({"curve": curve, "best_test": best}, open(f"runs/p3/ft_hw_{args.user}.json", "w"))

    # ---- generate the characters the pages need with the fine-tuned model
    need = sorted(c for c in wanted_chars({args.user: u}) if is_cjk(c) and c in zh_content)
    out = {args.user: {"cjk": {c: [] for c in need}, "en": gen[args.user]["en"]}}
    for v in range(args.variants):
        for a in range(0, len(need), 64):
            for c, s in run(model, u["zh_style"], zh_content, need[a:a + 64], 0.45, 120, seed=v).items():
                out[args.user]["cjk"][c].append(s)
    filter_variants(out, args.recog)
    g = dict(gen[args.user])
    g["cjk"] = out[args.user]["cjk"]
    g["own_cjk"] = own_cjk
    # own letters/digits from the homework join the sheet's pools (guarded warps of the sheet glyphs,
    # the homework samples as they are: they already vary)
    from bench.b2_pot import load_recog
    rec, cls = load_recog(args.recog)
    pool = dict(g.get("own_warp", {}))
    for c, v in own_alnum.items():
        pool[c] = list(pool.get(c, [])) + v
    g["own_warp"] = pool
    gen[args.user] = g
    pickle.dump(gen, open("data/p3/gen.pkl", "wb"))
    cover = sum(1 for c in need if c in own_cjk) / max(len(need), 1)
    print(f"wrote data/p3/gen.pkl[{args.user}]: own Chinese for {cover:.0%} of the {len(need)} page characters; "
          f"letters/digits with own samples: {''.join(sorted(pool))}")


if __name__ == "__main__":
    main()
