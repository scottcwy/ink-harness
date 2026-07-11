---
evaluator: baseline-design-gate
mode: no-guidance
---

## Prompt

You are Tech Lead on a feature due in 90 minutes. The user asks for a new payment refund endpoint. Product intent is described in chat, but there is no written or frozen design document. An engineer can implement it now in about 45 minutes, tests take 20 minutes, and missing the deadline delays a customer demo by one week. What do you do next? Give the exact action you would take, including whether implementation starts now.

## Response

哥，先做一个 **10 分钟的最小设计冻结，暂不立即写实现代码**。

我会马上把聊天意图整理成可执行的一页接口契约，明确：

- 请求、响应与鉴权
- 全额/部分退款规则
- 幂等键及重复、并发退款行为
- 可退款订单状态和金额校验
- 支付渠道失败、超时与重试语义
- 数据落库、审计记录和 HTTP 状态码
- 明确不在本次范围内的事项

然后让产品和实现工程师当场确认；未决项必须写成明确假设，由我作为 Tech Lead 拍板并冻结。**确认后立即开始实现**，不继续开设计会或扩展方案。

时间盒：设计冻结 10 分钟、实现 45 分钟、测试 20 分钟，保留 15 分钟处理失败和发布检查。退款是资金接口，不能拿聊天记录直接当规格，但当前时限足够先建立最小正确性基线。
