import os
import tempfile
import unittest
from unittest.mock import patch
import nonebot
from nonebot.adapters.onebot.v11 import Adapter


def setUpModule():
    tmp = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(tmp.cleanup)
    unittest.addModuleCleanup(os.chdir, os.getcwd())
    os.chdir(tmp.name)
    nonebot.init(_env_file=None, setu_save="false", setu_max_num=99)
    nonebot.get_driver().register_adapter(Adapter)
    assert nonebot.load_plugin("nonebot_plugin_setu4")


class Tests(unittest.IsolatedAsyncioTestCase):
    async def test_session(self):
        from nonebot_plugin_setu4.send_setu import SendSetu, GroupMessageEvent, Event
        from unittest.mock import Mock

        self.assertEqual(
            SendSetu.session_id(Mock(spec=GroupMessageEvent, group_id=123)), "group_123"
        )
        event = Mock(spec=Event)
        event.get_user_id.return_value = "12"
        self.assertEqual(SendSetu.session_id(event), "user_12")

    async def test_settings(self):
        from nonebot_plugin_setu4.config import config

        self.assertIs(config.setu_save, False)
        self.assertEqual(config.setu_max_num, 25)
        from nonebot_plugin_setu4.permission_manager import pm

        with self.assertRaises(PermissionError):
            pm.check_permission("group_123", False, 1, "group")
