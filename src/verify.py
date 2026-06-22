"""Compara o X,y que extraímos dos PCAPs com o dataset .npy/.npz do Kim.

Como o Kim embaralhou e dividiu treino/teste, não há alinhamento linha-a-linha; a
comparação é **agregada**: contagem de linhas, proporção de ataque e a distribuição
(min/média/desv/percentis) de cada uma das 12 features. A ordem das colunas pode diferir,
então comparamos o *conjunto* de perfis de feature.
"""
from __future__ import annotations

import os
import numpy as np

OURS = "data/ours"
KIM = "data"


def _load_npz(path):
    return np.load(path)["a"]


def load_ours():
    X = _load_npz(os.path.join(OURS, "X.npz"))
    y = _load_npz(os.path.join(OURS, "y_bin.npz"))
    return X, y


def load_kim():
    Xtr = _load_npz(os.path.join(KIM, "X_train.npz"))
    Xte = _load_npz(os.path.join(KIM, "X_test.npz"))
    ytr = _load_npz(os.path.join(KIM, "y_train.npz"))
    yte = _load_npz(os.path.join(KIM, "y_test.npz"))
    return np.vstack([Xtr, Xte]), np.concatenate([ytr, yte])


def profile(X):
    """Perfil por coluna: (min, max, média, desv, %zeros)."""
    rows = []
    for j in range(X.shape[1]):
        c = X[:, j]
        rows.append((c.min(), c.max(), c.mean(), c.std(), float(np.mean(c == 0)) * 100))
    return rows


def main():
    Xo, yo = load_ours()
    Xk, yk = load_kim()
    print("=== Contagens ===")
    print(f"  nosso : {Xo.shape[0]:>10} linhas, {Xo.shape[1]} features, ataque={100*yo.mean():.3f}%")
    print(f"  kim   : {Xk.shape[0]:>10} linhas, {Xk.shape[1]} features, ataque={100*yk.mean():.3f}%")
    print(f"  delta linhas = {Xo.shape[0]-Xk.shape[0]:+d}")

    print("\n=== Perfil por coluna (min / max / média / desv / %zeros) ===")
    for name, X in [("NOSSO", Xo), ("KIM", Xk)]:
        print(f"\n  [{name}]")
        for j, (mn, mx, me, sd, z) in enumerate(profile(X)):
            print(f"   c{j:<2} min={mn:7.3f} max={mx:7.3f} mean={me:6.3f} std={sd:6.3f} zeros={z:5.1f}%")

    # tenta casar colunas por similaridade de perfil (média+%zeros), só informativo
    print("\n=== Casamento aproximado de colunas (nosso -> kim, por perfil) ===")
    Po = np.array([[r[2], r[4]] for r in profile(Xo)])  # mean, %zeros
    Pk = np.array([[r[2], r[4]] for r in profile(Xk)])
    # normaliza para comparar
    for j in range(len(Po)):
        d = np.abs(Pk - Po[j]).sum(axis=1)
        k = int(d.argmin())
        print(f"   nosso c{j:<2} ~ kim c{k:<2} (dist perfil={d[k]:.2f})")


if __name__ == "__main__":
    main()
