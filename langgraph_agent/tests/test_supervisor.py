"""The version 2 graph with a scripted worker."""

from mac_graph.supervisor import build_supervisor


class Worker:
    def __init__(self, *results):
        self.results, self.acted, self.runs = list(results), 0, 0

    def run(self, request):
        self.runs += 1
        self.acted, result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


async def run(*results):
    worker = Worker(*results)
    return await build_supervisor(worker).ainvoke({"goal": "x"}), worker.runs


async def test_done():
    final, runs = await run((3, (True, "Shelf 14B.")))
    assert (final["status"], final["answer"], runs) == ("done", "Shelf 14B.", 1)


async def test_a_crash_before_the_first_step_is_tried_again_once():
    final, runs = await run((0, RuntimeError("stopped")), (2, (True, "Done.")))
    assert (final["status"], runs) == ("done", 2)
    final, runs = await run((0, RuntimeError("stopped")), (0, RuntimeError("stopped")))
    assert (final["status"], runs) == ("failed", 2)


async def test_a_crash_after_a_step_is_never_repeated():
    final, runs = await run((1, RuntimeError("stopped")))
    assert (final["status"], runs) == ("failed", 1)


async def test_a_refusal_by_the_person_is_final():
    final, runs = await run((0, (False, "Okay, I left it.")))
    assert (final["answer"], runs) == ("Okay, I left it.", 1)


async def test_out_of_quota_is_not_tried_again():
    error = RuntimeError("limit reached")
    error.retry = False
    final, runs = await run((0, error))
    assert (final["answer"], runs) == ("limit reached", 1)
