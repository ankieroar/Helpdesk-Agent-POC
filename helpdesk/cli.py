"""Run the SAL loop with scripted replies or the school API."""

import argparse
import json

from .agent import DEFAULT_BUDGET, AgentResult, run_agent
from .model import ModelReply, ToolCall, school_chat
from .schemas import IntentResult

DEMO_QUESTIONS = {
    "order": "Đơn TM1001 của mình đến đâu rồi, SĐT 0000000000?",
    "stock": "Laptop LT01 còn bao nhiêu chiếc?",
    "missing-order": "Tra giúp mình xem đơn đang ở đâu?",
}


def run_demo(case: str, *, budget: int = DEFAULT_BUDGET) -> AgentResult:
    question = DEMO_QUESTIONS["order" if case == "loop" else case]
    if case == "stock":
        intent = IntentResult(intent="stock_check", order_id=None, phone=None)
        name, arguments = "check_stock", '{"sku":"LT01"}'
    elif case == "missing-order":
        intent = IntentResult(intent="order_status", order_id=None, phone=None)
        name, arguments = "track_order", "{}"
    else:
        intent = IntentResult(intent="order_status", order_id="TM1001", phone="0000000000")
        name, arguments = "track_order", '{"order_id":"TM1001"}'

    def scripted_chat(messages, tools):
        if tools is None:
            return ModelReply(content=intent.model_dump_json())
        if case != "loop" and messages[-1]["role"] == "tool":
            return ModelReply(content="Đã nhận kết quả tra cứu.")
        return ModelReply(tool_calls=(ToolCall(f"demo-{len(messages)}", name, arguments),))

    return run_agent(question, scripted_chat, budget=budget)


def main() -> int:
    parser = argparse.ArgumentParser(description="Chạy vòng lặp Helpdesk Agent SAL")
    parser.add_argument("question", nargs="?", help="Câu hỏi gửi tới API trường")
    parser.add_argument("--demo", choices=[*DEMO_QUESTIONS, "loop"], help="Thử một kịch bản offline")
    parser.add_argument("--budget", type=int, default=DEFAULT_BUDGET, help="Số lần gọi model tối đa")
    parser.add_argument("--tool-mode", choices=("json", "native"), default="json")
    parser.add_argument("--trace", action="store_true", help="Hiện trace JSON từng bước")
    args = parser.parse_args()
    if (args.demo is None) == (args.question is None):
        parser.error("Hãy nhập một câu hỏi hoặc chọn một kịch bản --demo.")
    if args.budget < 1:
        parser.error("--budget phải ít nhất là 1.")

    if args.demo:
        result = run_demo(args.demo, budget=args.budget)
        mode = "demo offline"
    else:
        try:
            with school_chat(tool_mode=args.tool_mode) as chat:
                result = run_agent(args.question, chat, budget=args.budget)
                mode = f"API trường · {chat.model} · {args.tool_mode}"
        except ValueError as error:
            parser.error(str(error))

    print(result.answer)
    print(f"[Chế độ {mode} | {result.steps}/{args.budget} bước | {result.stop_reason}]")
    if args.trace:
        for event in result.trace:
            print(json.dumps(event, ensure_ascii=False))
    return 0 if result.stop_reason in {"answered", "needs_input", "not_found", "human_handoff"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
