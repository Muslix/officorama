from typing import Protocol

from officorama.diagnose.domain.use import OwnUse


class OwnProcess(Protocol):
    def use(self) -> OwnUse: ...
