"""Run SAL with a shared model budget and a repeated-action stop condition."""

import json
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

from openai import APIError
from pydantic import ValidationError

from .classifier import ClassificationError, classify
from .model import Chat, Message, ModelProtocolError, ModelReply
from .schemas import PHONE_PATTERN, IntentResult
from .tools import SKU_PATTERN, TOOL_SCHEMAS, TOOLS, CheckStockArgs, TrackOrderArgs

DEFAULT_BUDGET = 8
REPEAT_LIMIT = 3

STATUS_TEXT = {
    "processing": "đang xử lý",
    "in_transit": "đang giao",
    "delivered": "đã giao",
    "cancelled": "đã hủy",
}

HANDOFFS = {
    "policy_question": "Bạn hãy liên hệ nhân viên Trạm Máy để xác nhận chính sách áp dụng.",
    "return_request": "Bạn hãy liên hệ nhân viên Trạm Máy để được hướng dẫn đổi hoặc trả hàng.",
    "refund_request": "Bạn hãy liên hệ nhân viên Trạm Máy để được xem xét yêu cầu hoàn tiền.",
}


@dataclass(frozen=True)
class AgentResult:
    answer: str
    intent: IntentResult | None
    steps: int
    stop_reason: str
    trace: list[dict[str, Any]]


class _BudgetExhausted(Exception):
    pass


def _verified_answer(tool: str, code: str, observation: dict[str, Any]) -> tuple[str, str]:
    if not observation["ok"]:
        if observation["error"] == "NOT_FOUND":
            return "not_found", f"SAL chưa tìm thấy mã {code}. {observation['hint']}"
        return "tool_error", observation["hint"]

    data = observation["data"]
    if tool == "check_stock":
        stock = f"còn {data['quantity']} chiếc" if data["quantity"] else "đã hết hàng"
        return "answered", f"{data['name']} ({data['sku']}) {stock}."

    answer = f"Đơn {data['order_id']} {STATUS_TEXT[data['status']]}."
    if data["status"] in {"processing", "in_transit"}:
        eta = data["estimated_delivery"]
        answer += f" Dự kiến giao ngày {eta}." if eta else " Chưa có ngày giao dự kiến."
    return "answered", answer


def run_agent(
    question: str,
    chat: Chat,
    *,
    budget: int = DEFAULT_BUDGET,
    repeat_limit: int | None = REPEAT_LIMIT,
) -> AgentResult:
    if budget < 1:
        raise ValueError("Ngân sách bước phải ít nhất là 1.")
    if repeat_limit is not None and repeat_limit < 2:
        raise ValueError("Ngưỡng phát hiện lặp phải ít nhất là 2.")

    trace: list[dict[str, Any]] = []
    seen: Counter[tuple[str, str]] = Counter()
    steps = 0
    intent = None

    def stop(reason: str, answer: str) -> AgentResult:
        trace.append({"step": steps, "event": "stop", "stop_reason": reason})
        return AgentResult(answer, intent, steps, reason, trace)

    def ask_model(
        messages: list[Message], tools: list[dict[str, Any]] | None, phase: str
    ) -> ModelReply:
        nonlocal steps
        if steps >= budget:
            raise _BudgetExhausted
        steps += 1
        trace.append({"step": steps, "event": "model_call", "phase": phase})
        return chat(messages, tools)

    def classify_message(prompt: str, text: str) -> str:
        reply = ask_model([
            {"role": "system", "content": prompt},
            {"role": "user", "content": text},
        ], None, "classify")
        return reply.content if not reply.tool_calls else ""

    if not question.strip():
        return stop("needs_input", "Bạn muốn tra đơn hàng hay kiểm tra tồn kho?")

    try:
        intent = classify(question, classify_message)
        if intent.intent in HANDOFFS:
            return stop("human_handoff", HANDOFFS[intent.intent])
        if intent.intent == "unknown":
            return stop("needs_input", "Bạn muốn tra đơn hàng hay kiểm tra tồn kho?")

        if intent.intent == "order_status":
            code = intent.order_id
            if code is None:
                return stop("needs_input", "Bạn gửi giúp mã đơn, ví dụ TM1001.")
            tool, field, arguments_model = "track_order", "order_id", TrackOrderArgs
        else:
            skus = set(re.findall(rf"\b{SKU_PATTERN}\b", question.upper()))
            if len(skus) != 1:
                return stop("needs_input", "Bạn cho SAL một SKU cần tra, ví dụ LT01.")
            code = skus.pop()
            tool, field, arguments_model = "check_stock", "sku", CheckStockArgs

        messages = [
            {
                "role": "system",
                "content": (
                    f"Bạn là SAL. Ý định đã xác minh là {intent.intent}. "
                    f"Hãy tra {code} bằng tool {tool} trước khi trả lời. "
                    "Gọi tối đa một tool mỗi lượt. Sau khi nhận kết quả, trả lời ngắn bằng tiếng Việt. "
                    "Nếu tool báo lỗi, giải thích lỗi dựa trên kết quả."
                ),
            },
            {"role": "user", "content": re.sub(rf"\b{PHONE_PATTERN}\b", "[SĐT]", question)},
        ]
        offered = [TOOL_SCHEMAS[tool]]
        observation = None

        while True:
            reply = ask_model(messages, offered, "lookup")
            if not reply.tool_calls:
                if observation is None or not reply.content.strip():
                    raise ModelProtocolError("final_without_verified_lookup")
                reason, answer = _verified_answer(tool, code, observation)
                return stop(reason, answer)

            if len(reply.tool_calls) != 1:
                raise ModelProtocolError("multiple_tool_calls")
            call = reply.tool_calls[0]
            if call.name != tool or not call.id:
                raise ModelProtocolError("tool_not_allowed")
            try:
                arguments = arguments_model.model_validate_json(call.arguments).model_dump()
            except ValidationError as error:
                raise ModelProtocolError("invalid_tool_arguments") from error
            if arguments[field] != code:
                raise ModelProtocolError("unexpected_lookup_code")

            action = (tool, json.dumps(arguments, sort_keys=True))
            seen[action] += 1
            if repeat_limit is not None and seen[action] >= repeat_limit:
                trace.append({
                    "step": steps, "event": "repeat_blocked", "tool": tool,
                    "arguments": arguments, "occurrences": seen[action],
                })
                return stop("loop_detected", "SAL phát hiện truy vấn lặp lại. Bạn hãy liên hệ nhân viên.")

            observation = TOOLS[tool](**arguments)
            trace.append({
                "step": steps, "event": "tool_result", "tool": tool,
                "arguments": arguments, "result": observation,
            })
            messages.extend([
                {"role": "assistant", "tool_calls": [call.as_message()]},
                {
                    "role": "tool", "tool_call_id": call.id,
                    "content": json.dumps(observation, ensure_ascii=False),
                },
            ])
    except _BudgetExhausted:
        return stop("budget_exhausted", "SAL đã dùng hết số bước mà chưa hoàn tất. Bạn hãy liên hệ nhân viên.")
    except ClassificationError:
        return stop("schema_error", "SAL chưa phân loại được câu hỏi. Bạn hãy thử diễn đạt lại.")
    except ModelProtocolError as error:
        trace.append({"step": steps, "event": "model_action_rejected", "code": str(error)})
        return stop("invalid_action", "SAL chưa xác minh được kết quả. Bạn hãy thử lại hoặc liên hệ nhân viên.")
    except (APIError, TimeoutError) as error:
        trace.append({"step": steps, "event": "model_error", "code": type(error).__name__})
        return stop("model_error", "Không gọi được API trường. Bạn hãy thử lại sau.")
