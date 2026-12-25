# Regression: resolve_order_rows picks (A)/(B)/(C) from party's latest dispatch slip (read-only, main DB)
import os, sys, asyncio, pytest
sys.path.insert(0, "/app/backend")
from motor.motor_asyncio import AsyncIOMotorClient
import ai_tools

CID = "818018d7-8dc2-49c6-b8b1-03cea91ad694"  # SHREE AMBA INDUSTRIES


def _resolve(written):
    async def go():
        db = AsyncIOMotorClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))["test_database"]
        cust = await db.customers.find_one({"id": CID}, {"_id": 0})
        if not cust:
            return None
        r = await ai_tools.resolve_order_rows(db, cust, [{"item_name": written, "written_as": written, "quantity": 66}])
        return r[0]
    return asyncio.run(go())


@pytest.mark.parametrize("w", ["side stand spl", "side stand splendor", "SS splendor"])
def test_untyped_uses_last_dispatch(w):
    r = _resolve(w)
    if r is None:
        pytest.skip("customer not present")
    assert r["item_name"] == "SIDE STAND SPLENDOR (B)"
    assert r["source"] == "dispatch_history"
    assert "last dispatch slip #1904" in (r["kit_note"] or "")


@pytest.mark.parametrize("w,exp", [("side stand splendor a", "SIDE STAND SPLENDOR (A)"),
                                   ("side stand spl type c", "SIDE STAND SPLENDOR (C)"),
                                   ("side stand spl (c)", "SIDE STAND SPLENDOR (C)"),
                                   ("side stand splendor bs6", "SIDE STAND SPLENDOR BS6")])
def test_explicit_type_respected(w, exp):
    r = _resolve(w)
    if r is None:
        pytest.skip("customer not present")
    assert r["item_name"] == exp
    assert r["source"] != "dispatch_history"


def test_centre_stand_unaffected():
    r = _resolve("c stand splendor")
    if r is None:
        pytest.skip("customer not present")
    assert "CENTER STAND" in r["item_name"]
