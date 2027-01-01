"""Audit shunt inventories before and after importing self-contained IEEE fixtures."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
import pandapower as pp
from pandapower.converter.pypowsybl.from_pypowsybl import from_pypowsybl
import pypowsybl.network as pn
from grid_shunt_check import audit_conversion


def compare(source, path):
    source.save(str(path), format="XIIDM")
    target = from_pypowsybl(str(path))
    voltage = source.get_voltage_levels()["nominal_v"]
    attrs = ["voltage_level_id", "bus_breaker_bus_id", "connected", "g", "b"]
    shunts = source.get_shunt_compensators(attributes=attrs)
    before = [
        dict(id=key, bus=row.bus_breaker_bus_id, kv=float(voltage.at[row.voltage_level_id]),
             g=float(row.g) if np.isfinite(row.g) else 0.0, b=float(row.b), connected=bool(row.connected))
        for key, row in shunts.iterrows()
    ]
    after = [
        dict(name=row["name"], bus=target.bus.at[row.bus, "name"], p_mw=float(row.p_mw),
             q_mvar=float(row.q_mvar), vn_kv=float(row.vn_kv), step=int(row.step),
             in_service=bool(row.in_service))
        for _, row in target.shunt.iterrows()
    ]
    assert before, "a case with a shunt is required"
    result = audit_conversion(before, after, 1e-6)
    print(path.stem, "source", len(before), "imported", len(after), "mismatches", result["failed"])
    if result["failed"]:
        print("Inventory mismatch", [r for r in result["checks"] if r["issues"]][:4])
        return False
    pp.runpp(target, numba=False)
    assert target.converged
    for i, row in target.shunt.iterrows():
        ratio = target.res_bus.vm_pu.at[row.bus] * target.bus.vn_kv.at[row.bus] / row.vn_kv
        expected = row.q_mvar * row.step * ratio**2 if row.in_service else 0.0
        np.testing.assert_allclose(target.res_shunt.q_mvar.at[i], expected, atol=1e-7)
    print(path.stem, "converged and checked all reactive readings")
    return True


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        results = [
            compare(factory(), Path(tmp) / f"ieee{size}.xiidm")
            for size, factory in ((14, pn.create_ieee14), (118, pn.create_ieee118))
        ]
    sys.exit(0 if all(results) else 1)
