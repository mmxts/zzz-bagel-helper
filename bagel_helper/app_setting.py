"""贝果助手增强的设置声明（内嵌页面，不是弹窗）。"""

from one_dragon_qt.services.app_setting.app_setting_provider import (
    AppSettingProvider,
    SettingType,
)

from . import const


class BagelHelperAppSetting(AppSettingProvider):
    """贝果助手增强的设置声明。"""

    app_id: str = const.APP_ID
    setting_type: SettingType = SettingType.INTERFACE

    @staticmethod
    def get_setting_cls() -> type:
        from .gui.setting_interface import BagelHelperSettingInterface

        return BagelHelperSettingInterface
