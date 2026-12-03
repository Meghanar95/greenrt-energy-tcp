"""APFD, cost-cognizant APFDc with energy as cost (APFD-E), budgeted detection."""

def first_detect(order, fault_killers):
    pos = {t: i for i, t in enumerate(order)}
    return [min((pos[t] for t in k if t in pos), default=None) for k in fault_killers]

def apfd(order, fault_killers):
    n, m = len(order), len(fault_killers)
    if m == 0: return None
    tf = first_detect(order, fault_killers)
    tf = [x + 1 if x is not None else n + 1 for x in tf]      # undetected -> after the suite
    return 1 - sum(tf) / (n * m) + 1 / (2 * n)

def apfd_cost(order, fault_killers, cost):
    """Elbaum et al. APFDc with uniform fault severity; cost = energy (J) or time (s)."""
    m = len(fault_killers)
    if m == 0: return None
    c = [cost[t] for t in order]; total = sum(c)
    tf = first_detect(order, fault_killers)
    s = 0.0
    for x in tf:
        if x is None: continue
        s += sum(c[x:]) - 0.5 * c[x]
    return s / (total * m)

def budget_detection(order, fault_killers, cost, frac):
    """Share of faults detected when only `frac` of the full-suite cost may be spent."""
    m = len(fault_killers)
    if m == 0: return None
    cap = frac * sum(cost[t] for t in order); spent, ran = 0.0, set()
    for t in order:
        if spent + cost[t] > cap: break
        spent += cost[t]; ran.add(t)
    return sum(1 for k in fault_killers if k & ran) / m

def cost_to_first_failure(order, failing, cost):
    s = 0.0
    for t in order:
        s += cost[t]
        if t in failing: return s
    return None
