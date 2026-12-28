import numpy as np
from qiskit import QuantumCircuit
from qiskit.circuit.library import DiagonalGate
from qiskit.primitives import StatevectorSampler

# ============================================================
# 1. Fast Huckel Pi-Hamiltonian for B/N-Doped Naphthalene
# ============================================================
# Naphthalene 10-carbon adjacency (0,1 = central bridgehead C; 2..9 = 8 C-H sites)
BONDS = [
    (0, 1), (0, 2), (0, 4), (1, 3), (1, 5),
    (2, 6), (6, 7), (7, 3), (4, 8), (8, 9), (9, 5)
]
CH_SITES = [2, 3, 4, 5, 6, 7, 8, 9]  # 8 substitutable positions
BETA_EV = 2.70  # Standard PAH resonance integral |beta| in eV

def huckel_gap_ev(b_site, n_site):
    """Compute pi HOMO-LUMO gap (eV) for B-N co-doped naphthalene."""
    H = np.zeros((10, 10))
    for i, j in BONDS:
        H[i, j] = H[j, i] = -BETA_EV
    # Standard heteroatom Coulomb shifts (B = electron-deficient, N = electron-rich)
    H[b_site, b_site] = +0.5 * BETA_EV
    H[n_site, n_site] = -0.5 * BETA_EV
    eigvals = np.linalg.eigvalsh(H)
    # 10 pi electrons -> HOMO = index 4, LUMO = index 5
    return eigvals[5] - eigvals[4]

# Build 6-qubit chemical space (64 states: 56 valid B-N pairs + 8 padding states)
isomers = []
for b_idx in range(8):
    for n_idx in range(8):
        if b_idx != n_idx:
            b_site, n_site = CH_SITES[b_idx], CH_SITES[n_idx]
            gap = huckel_gap_ev(b_site, n_site)
            isomers.append((b_site, n_site, gap))

all_gaps = [g for _, _, g in isomers]
print(f"Pristine naphthalene Huckel gap: {1.236 * BETA_EV:.3f} eV")
print(f"B-N doped gap range: [{min(all_gaps):.3f}, {max(all_gaps):.3f}] eV")

# Target the most red-shifted isomers (bottom 15% of the gap distribution)
TARGET_MIN = min(all_gaps) - 0.01
TARGET_MAX = float(np.percentile(all_gaps, 15))

marked_indices = [
    idx for idx, (_, _, gap) in enumerate(isomers)
    if TARGET_MIN <= gap <= TARGET_MAX
]

N = 64
n_qubits = 6
M = len(marked_indices)
if M == 0:
    raise ValueError("No isomers fell inside the target gap window; widen TARGET_MIN/TARGET_MAX.")

print(f"Search space: N = {N} states (56 B-N isomers)")
print(f"Target gap window: [{TARGET_MIN:.3f}, {TARGET_MAX:.3f}] eV")
print(f"Marked viable isomers: M = {M} (true fraction a = M/N = {M/N:.4f})")

# ============================================================
# 2. Build Grover Phase Oracle & Diffuser (Qiskit 2.x)
# ============================================================
oracle_diag = np.ones(N, dtype=complex)
for idx in marked_indices:
    oracle_diag[idx] = -1.0

diffuser_diag = -np.ones(N, dtype=complex)
diffuser_diag[0] = 1.0

def grover_iteration(n_q, o_diag, d_diag):
    qc = QuantumCircuit(n_q, name="Q")
    qc.append(DiagonalGate(o_diag), range(n_q))
    qc.h(range(n_q))
    qc.append(DiagonalGate(d_diag), range(n_q))
    qc.h(range(n_q))
    return qc

Q_gate = grover_iteration(n_qubits, oracle_diag, diffuser_diag)

# Optimal Grover iterations: floor((pi/4) * sqrt(N/M))
n_iters = max(1, int(np.floor((np.pi / 4) * np.sqrt(N / M))))
qc_grover = QuantumCircuit(n_qubits)
qc_grover.h(range(n_qubits))
for _ in range(n_iters):
    qc_grover.append(Q_gate, range(n_qubits))
qc_grover.measure_all()

# Run Grover Search with StatevectorSampler
sampler = StatevectorSampler()
job = sampler.run([qc_grover], shots=2048)
counts = job.result()[0].data.meas.get_counts()
top_hits = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:8]

print(f"\n--- Grover Search Results ({n_iters} iterations, 2048 shots) ---")
for bitstr, cnt in top_hits:
    idx = int(bitstr, 2)
    if idx < len(isomers):
        b_s, n_s, gap = isomers[idx]
        tag = "MATCH" if idx in marked_indices else "miss"
        print(f"State |{bitstr}> (idx {idx:2d}): B@{b_s}, N@{n_s} | Gap = {gap:.3f} eV | {cnt:4d} shots [{tag}]")

# ============================================================
# 3. Quantum Amplitude Estimation (QAE via QPE on Q)
# ============================================================
# Estimate fraction a = M/N using m=5 evaluation qubits (32 phase bins)
m_eval = 5
qc_qae = QuantumCircuit(m_eval + n_qubits, m_eval)
qc_qae.h(range(m_eval + n_qubits))

# Controlled-Q^(2^k) powers
Q_ctrl = Q_gate.to_gate().control(1)
for k in range(m_eval):
    for _ in range(2**k):
        qc_qae.append(Q_ctrl, [k] + list(range(m_eval, m_eval + n_qubits)))

# Inverse QFT on evaluation register
def iqft(qc, qubits):
    n = len(qubits)
    for i in range(n // 2):
        qc.swap(qubits[i], qubits[n - 1 - i])
    for j in range(n):
        for k in range(j):
            qc.cp(-np.pi / (2**(j - k)), qubits[k], qubits[j])
        qc.h(qubits[j])

iqft(qc_qae, list(range(m_eval)))
qc_qae.measure(range(m_eval), range(m_eval))

job_qae = sampler.run([qc_qae], shots=2048)
qae_counts = job_qae.result()[0].data.c.get_counts()
best_y = int(max(qae_counts, key=qae_counts.get), 2)
theta_est = np.pi * best_y / (2**m_eval)
a_est = np.sin(theta_est)**2

print(f"\n--- Quantum Amplitude Estimation (m = {m_eval} eval qubits) ---")
print(f"Peak QPE integer y:  {best_y} / {2**m_eval}")
print(f"Estimated fraction:  a_est  = {a_est:.4f}  (M_est = {a_est * N:.2f})")
print(f"Exact fraction:      a_true = {M/N:.4f}  (M     = {M})")