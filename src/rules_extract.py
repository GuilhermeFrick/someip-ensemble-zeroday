"""Camada 1 (REGRAS) — flags determinísticos por pacote, a partir dos campos de protocolo
crus (não das features normalizadas). Estilo Luo (whitelist + estado), aprendidos do benigno.

Regras (genéricas, deployáveis — não dependem de conhecer o ataque a priori):
  R1 unknown_service : service_id (externo) fora do conjunto observado no benigno
                       (pega relay 0x100B e qualquer serviço-fantasma novo)
  R2 unknown_sd_offer: entrada SD OfferService anunciando service_id fora do conjunto benigno
                       (pega o flood de identificadores do fuzzing)
  R3 sd_withdraw     : entrada SD OfferService com TTL=0 (stopOffer / spoofing de MITM)
  R4 flood           : taxa de pacotes por src acima do percentil 99,9 do benigno

A ordem dos pacotes é idêntica à de extract_ext.py (mesmos arquivos, mesma ordem, mesmo
descarte de não-IP), então as flags alinham linha a linha com data/ours_ext/X.npz.

Reproduzir: python src/rules_extract.py --out data/ours_ext
"""
from __future__ import annotations

import argparse
import os
from collections import defaultdict, deque

import numpy as np
from scapy.utils import RawPcapReader

import someip
from someip import SD_OFFER
from extract import BENIGN_FILE, ATTACK_FILES, PCAP_DIR_DEFAULT, _ts

RELAY = 0x100B
RULE_NAMES = ["unknown_service", "unknown_sd_offer", "sd_withdraw", "flood"]


def learn_benign(pcap_dir, max_packets=None):
    """Conjunto de service_ids do benigno + limiar de taxa (p99.9)."""
    svc = set()
    sd_offered = set()
    rates = []
    src_ts = defaultdict(lambda: deque(maxlen=1000))
    n = 0
    for raw, meta in RawPcapReader(os.path.join(pcap_dir, BENIGN_FILE)):
        n += 1
        if max_packets and n > max_packets:
            break
        p = someip.parse(raw, _ts(meta))
        if p is None:
            continue
        if p.service_id >= 0:
            svc.add(p.service_id)
        for (et, sid, iid, ttl) in p.sd_entries:
            if et == SD_OFFER:
                sd_offered.add(sid)
        wt = src_ts[p.src]; wt.append(p.ts)
        if len(wt) >= 2:
            d = wt[-1] - wt[0]
            rates.append((len(wt) - 1) / d if d > 0 else len(wt))
    thr_rate = float(np.percentile(rates, 99.9)) if rates else 1e9
    return svc, sd_offered, thr_rate


def rule_flags_file(path, svc_ok, offered_ok, thr_rate, max_packets=None):
    src_ts = defaultdict(lambda: deque(maxlen=1000))
    flags = []
    n = 0
    for raw, meta in RawPcapReader(path):
        n += 1
        if max_packets and n > max_packets:
            break
        p = someip.parse(raw, _ts(meta))
        if p is None:
            continue
        r1 = 1 if (p.service_id >= 0 and p.service_id != 0xFFFF and p.service_id not in svc_ok) else 0
        r2 = 0; r3 = 0
        for (et, sid, iid, ttl) in p.sd_entries:
            if et == SD_OFFER:
                if ttl == 0:
                    r3 = 1
                elif sid not in offered_ok:
                    r2 = 1
        wt = src_ts[p.src]; wt.append(p.ts)
        rate = 0.0
        if len(wt) >= 2:
            d = wt[-1] - wt[0]
            rate = (len(wt) - 1) / d if d > 0 else len(wt)
        r4 = 1 if rate > thr_rate else 0
        flags.append((r1, r2, r3, r4))
    return flags


def run(pcap_dir, out_dir, max_packets=None):
    print("[1/2] aprendendo do benigno (whitelist de serviços + limiar de taxa)...")
    svc_ok, offered_ok, thr_rate = learn_benign(pcap_dir, max_packets)
    print(f"      serviços benignos: {sorted(hex(s) for s in svc_ok)}")
    print(f"      SD offered benignos: {sorted(hex(s) for s in offered_ok)}")
    print(f"      limiar de taxa (p99.9): {thr_rate:.1f} pkt/s")

    all_flags = []
    files = [BENIGN_FILE] + list(ATTACK_FILES.keys())
    for fname in files:
        path = os.path.join(pcap_dir, fname)
        if not os.path.exists(path):
            continue
        f = rule_flags_file(path, svc_ok, offered_ok, thr_rate, max_packets)
        all_flags.extend(f)
        arr = np.array(f)
        fired = (arr.sum(axis=1) > 0).mean() * 100 if len(arr) else 0
        print(f"  {fname:38} pkts={len(f):>8} disparo={fired:5.1f}%")

    R = np.array(all_flags, dtype=np.int8)
    np.savez_compressed(os.path.join(out_dir, "rules.npz"), a=R)
    import json
    json.dump(RULE_NAMES, open(os.path.join(out_dir, "rule_names.json"), "w"), indent=2)
    print(f"\nOK: rules={R.shape} -> {out_dir}/rules.npz  (qualquer regra: {(R.sum(1)>0).mean()*100:.2f}%)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pcap-dir", default=PCAP_DIR_DEFAULT)
    ap.add_argument("--out", default="data/ours_ext")
    ap.add_argument("--max-packets", type=int, default=None)
    a = ap.parse_args()
    run(a.pcap_dir, a.out, a.max_packets)
