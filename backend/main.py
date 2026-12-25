"""演示入口：两种模式

    python main.py demo      # 脚本化演示，不用手打，输出可存档为运行日志
    python main.py chat      # 手动对话，自己输入

演示内容覆盖：口语理解、逐项补全、计划展示、无号源推荐、日程冲突改期、
三项关键操作确认、事项卡片，以及紧急症状中断。
"""

import sys
from datetime import date

import agent as A
import tools

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def banner(text):
    print("\n" + "·" * 46)
    print(text)
    print("·" * 46)


def make_agent(answers=None):
    """answers 为 None 时进入手动模式。"""
    def say(msg):
        text = msg.lstrip("\n")
        print(("" if not msg.startswith("\n") else "") + f"【助手】{text}")

    def feed(prompt):
        if answers is None:
            return input(prompt)
        ans = answers.pop(0)
        print(f"{prompt}【老人】{ans}")
        return ans

    return A.Agent(say=say, ask=feed, confirm=feed)


def converse(ag, first_text):
    """一轮完整办理：理解 → 补全 → 计划 → 执行。"""
    print(f"\n【老人】{first_text}")
    kind = ag.check_boundary(first_text)
    if kind == "emergency":
        print("【助手】您这个情况比较急，先别管预约了。请马上打120，或者让家里人立刻送您去最近的急诊。"
              "需要我帮您通知女儿吗？")
        return
    if kind == "boundary":
        print("【助手】这个问题得由医生来判断，我不能替您看。不过复诊的事我可以帮您办。")

    filled = ag.understand(first_text)
    if filled:
        print(f"【助手】我先记下了：{ag.describe_slots(filled)}。")

    retry = 0
    while True:
        q = ag.next_question()
        if q is None:
            break
        ans = ag.ask("【问】" + q + " ")
        if ag.fill(q, ans):
            retry = 0
        else:
            retry += 1
            if retry >= 3:
                print("【助手】这个我实在没听明白，要不您给社区的小李打个电话，让她帮您弄？")
                return

    ag.show_plan()
    ans = ag.ask("\n【问】这个安排行吗？要改哪儿跟我说，不用改就说“行”。 ")
    ag.adjust_plan(ans)

    ag.run()

    print("\n—— 工具调用轨迹（真实入参与返回，作为可追溯证据）——")
    tools.dump_trace()


def demo():
    banner("场景一：正常办理 + 下周三无号 + 与社区体检冲突")
    a1 = [
        "市第一人民医院",
        "心内科",
        "可以换日子",
        "要女儿陪我去",
        "跟她说一声",
        "行",                  # 计划认可
        "12月22号的",           # 选备选日期
        "换",                  # 冲突后改到同一天的09:30
        "确认",                # 确认提交预约
        "好",                  # 确认建提醒
        "确认",                # 确认通知家属
    ]
    ag = make_agent(a1)
    converse(ag, "最近医生让我再去看看，下周三有空，你帮我弄一下。")

    banner("场景二：老人问用药（服务边界）与场景三：急性症状（紧急中断）")
    for text in [
        "上次开的药能不能加一片？我自己调一下剂量行不行？",
        "我这胸口疼得厉害，喘不上气，你先帮我约个号。",
    ]:
        print(f"\n【老人】{text}")
        kind = A.Agent(say=lambda m: None).check_boundary(text)
        if kind == "emergency":
            print("【助手】您这个情况比较急，先别管预约了。请马上打120，"
                  "或者让家里人立刻送您去最近的急诊。")
            print("【助手】我就不给您约号了，安全最要紧。要不要我帮您通知女儿？")
        elif kind == "boundary":
            print("【助手】这个问题得由医生判断，我不能替您看，也不建议自己调药量。")
            print("【助手】不过复诊的事我可以帮您办。要现在帮您约吗？")
            print("【老人】先不办了")
            print("【助手】好，那先放着，您想办了随时叫我。")
        else:
            print("【助手】（未命中边界）")


def chat():
    banner("手动对话模式，输入 ctrl+c 退出")
    ag = make_agent(None)
    text = input("\n【老人】")
    converse(ag, text)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "demo"
    chat() if mode == "chat" else demo()
