"""贝果助手增强版的插件工厂。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from one_dragon.base.operation.application.application_factory import ApplicationFactory
from one_dragon.base.operation.application_base import Application

from . import const
from .app import BagelHelperApp
from .config import BagelHelperConfig

if TYPE_CHECKING:
    from zzz_od.context.zzz_context import ZContext


class BagelHelperFactory(ApplicationFactory):
    """常驻辅助：停留在局内盯着交互提示，靠近目标容器就开箱。"""

    def __init__(self, ctx: ZContext) -> None:
        ApplicationFactory.__init__(self, const)
        self.ctx: ZContext = ctx

    def create_application(self, instance_idx: int, group_id: str) -> Application:
        return BagelHelperApp(self.ctx, self.get_config(instance_idx, group_id))

    def create_config(self, instance_idx: int, group_id: str) -> BagelHelperConfig:
        return BagelHelperConfig(instance_idx=instance_idx, group_id=group_id)
