import tools
import traces

OUTCOME = {
    "stopped": "final_answer",
    "final": "Refunded £20 ✓",
    "messages": [{"role": "user", "content": "Refund A100"}],
}


def save(folder, label="manual"):
    return traces.save_trace(
        "Refund A100", OUTCOME, tools.shop, "test-model", label, folder
    )


def test_saved_run_can_be_read_back(tmp_path):
    tools.reset_shop()
    tools.issue_refund("A100", 20)
    trace = traces.load_trace(save(tmp_path / "results"))
    assert trace["request"] == "Refund A100"
    assert trace["model"] == "test-model"
    assert trace["final"] == OUTCOME["final"]
    assert trace["messages"] == OUTCOME["messages"]
    assert trace["shop_after"]["ledger"] == [{"order_id": "A100", "amount": 20}]


def test_file_keeps_its_values_after_the_shop_is_reset(tmp_path):
    tools.reset_shop()
    tools.issue_refund("A100", 20)
    path = save(tmp_path)
    tools.reset_shop()
    assert len(traces.load_trace(path)["shop_after"]["ledger"]) == 1


def test_each_run_gets_its_own_file(tmp_path):
    tools.reset_shop()
    save(tmp_path, "first")
    save(tmp_path, "second")
    assert len(list(tmp_path.glob("*.json"))) == 2


def test_very_quick_runs_never_clash(tmp_path):
    tools.reset_shop()
    paths = [save(tmp_path, "same") for _ in range(100)]
    assert len(set(paths)) == 100
    assert paths == sorted(paths)
