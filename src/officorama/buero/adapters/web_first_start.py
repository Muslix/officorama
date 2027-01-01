"""`/api/erster-start` und `/api/vorfuehrung`: die Seite beim allerersten Start."""

from fastapi import APIRouter, HTTPException

from officorama.buero.application.first_steps import FirstSteps
from officorama.programm.domain.stage import StageError
from officorama.shared.language import Say, sentence


def first_start_routes(steps: FirstSteps, say: Say) -> APIRouter:
    router = APIRouter()

    @router.get("/erster-start")
    async def look() -> dict[str, object]:  # pyright: ignore[reportUnusedFunction]
        found = await steps.look()
        return {
            "offen": found.due,
            "claude": {"da": found.claude.installed, "anmeldung": found.claude.sign_in},
            "system": found.surroundings.system,
            "liest": found.surroundings.reads,
            "speichert": found.surroundings.keeps,
            "vorfuehrung": found.demonstration,
        }

    @router.post("/vorfuehrung")
    async def demonstrate() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        try:
            address = await steps.demonstrate()
        except StageError:
            raise HTTPException(503, say(sentence("refusal.no_demo"))) from None
        if address is None:
            raise HTTPException(404, say(sentence("refusal.no_demo")))
        return {"adresse": address}

    return router
