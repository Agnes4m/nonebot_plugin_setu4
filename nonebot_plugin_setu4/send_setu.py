import asyncio
import contextlib
import random
import time
from re import sub
from typing import Tuple

import nonebot
from loguru import logger
from nonebot.adapters.onebot.v11 import (
    GroupMessageEvent,
    Bot,
    Event,
    Message,
    MessageSegment,
)
from nonebot.matcher import Matcher
from nonebot.params import RegexGroup


from .get_data import get_data
from .permission_manager import pm
from .setu_message import setu_sendmessage


class SendSetu:
    @staticmethod
    def session_id(event: Event) -> str:
        if isinstance(event, GroupMessageEvent):
            return f"group_{event.group_id}"
        return f"user_{event.get_user_id()}"

    @staticmethod
    async def setu_handle(
        bot: Bot, matcher: Matcher, event: Event, args: Tuple = RegexGroup()
    ) -> None:  # sourcery skip: low-code-quality
        """发送色图的处理函数"""
        # 获取用户输入的参数
        r18flag = args[2]
        key = sub("['\"]", "", args[3])  # 去掉引号防止sql注入
        num = int(sub(r"[张|个|份|x|✖️|×|X|*]", "", args[1])) if args[1] else 1

        # 根据会话类型生成session_id
        session_id = SendSetu.session_id(event)
        user_type = "group" if isinstance(event, GroupMessageEvent) else "private"

        # 权限检查
        try:
            user_type = (
                "SU"
                if (str(event.get_user_id()) in nonebot.get_driver().config.superusers)
                else user_type
            )
            r18, num, withdraw_time = pm.check_permission(
                session_id, r18flag, num, user_type
            )
        except PermissionError as e:
            await matcher.finish(str(e), at_sender=True)

        # 色图图片质量, 如果num为3-6质量为70,如果num为7-max质量为50,其余为95(图片质量太高发起来太费时间了)
        # quality = 95就是原图
        if num >= 3 and num <= 6:
            quality = 70
        elif num >= 7:
            quality = 50
        else:
            quality = 95
        if num >= 3:
            await matcher.send(
                f"由于数量过多请等待\n当前图片质量为{quality}\n3-6:quality = 70\n7+:quality = 50"
            )

        # key按照空格切割为数组, 用于多关键词搜索, 并且把数组中的空元素去掉
        key = key.split(" ")
        key = [word.strip() for word in key if word.strip()]

        # 控制台输出
        flag_log = f"\nR18 == {str(r18)}\nkeyword == {key}\nnum == {num}\n"
        logger.info(f"key = {key}\tr18 = {r18}\tnum = {num}")
        # 记录时间, 计算CD用
        pm.update_last_send(session_id)

        # data是数组套娃, 数组中的每个元素内容为: [图片, 信息, True/False, url]
        try:
            data = await get_data.get_setu(key, num, r18, quality)
        except Exception as e:
            await matcher.finish(repr(e), at_sender=True)

        # 发送的消息列表
        message_list = []
        for pic in data:
            if pic[2]:
                msg = Message(
                    MessageSegment.text(
                        f"{random.choice(setu_sendmessage)}{flag_log}{pic[1]}"
                    )
                )
                msg.append(MessageSegment.image(pic[0]))
                message_list.append(msg)
                flag_log = ""
            else:
                message_list.append(
                    Message(MessageSegment.text("图片获取失败，请稍后重试"))
                )
        if not message_list:
            await matcher.finish("没有匹配结果")

        # 为后面撤回消息做准备
        setu_msg_id = []

        # 尝试发送
        try:
            start_time = time.time()  # 记录开始发送的时间
            # 如果是群聊并且env设置了群聊转发, 那么就转发
            if isinstance(event, GroupMessageEvent) and pm.group_forward_msg:
                msgs = [
                    {
                        "type": "node",
                        "data": {
                            "name": "setu-bot",
                            "uin": bot.self_id,
                            "content": msg,
                        },
                    }
                    for msg in message_list
                ]
                # 发送转发消息, 并且记录消息id, 撤回用
                setu_msg_id.append(
                    (
                        await bot.call_api(
                            "send_group_forward_msg",
                            group_id=event.group_id,
                            messages=msgs,
                        )
                    )["message_id"]
                )
            else:
                # 非群聊直接发送
                for msg in message_list:
                    result = await bot.send(event, msg)
                    if result and "message_id" in result:
                        setu_msg_id.append(result["message_id"])
                    await asyncio.sleep(0.5)
        except Exception as e:
            logger.warning(repr(e))
            await matcher.finish(
                message=Message(f"消息可能被风控了，图发不出来，错误信息{repr(e)}"),
                at_sender=True,
            )

        # 自动撤回涩图
        if withdraw_time != 0:
            with contextlib.suppress(Exception):
                time_left = (
                    withdraw_time + start_time - time.time()
                )  # 计算从开始发送到目前仍剩余的保留时间
                await asyncio.sleep(1 if time_left <= 0 else time_left)
                for msg_id in setu_msg_id:
                    await bot.delete_msg(message_id=msg_id)


send_setu = SendSetu()
