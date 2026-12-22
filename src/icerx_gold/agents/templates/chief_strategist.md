# Chief strategist · v1

Input schema: verified emphasis enum (balance/upside/downside/uncertainty),
E1/E2/E4, selected identifiers from the registry. Output schema: one
Finding(stage=strategist, role=strategist, evidence_ids=[E1,E2,E4]). Summarize
application-owned evidence. Do not emit trade advice or calibrated market
probabilities. Language is selected by output_language.

## en.balance
Read the upper and lower modeled endpoints together, then inspect the assumptions.

## zh.balance
并列阅读模拟区间的上、下端点，再检查输入假设。

## en.upside
Inspect the upper modeled endpoint without treating it as a target; review the lower endpoint too.

## zh.upside
关注模拟上端点，但不要将其当作目标价格；同时检查模拟下端点。

## en.downside
Inspect the lower modeled endpoint without treating it as a floor; review the upper endpoint too.

## zh.downside
关注模拟下端点，但不要将其当作价格下限；同时检查模拟上端点。

## en.uncertainty
Prioritize what was not measured, then compare the conditional outcomes and assumptions.

## zh.uncertainty
优先明确未被测量的因素，再比较各条件下的模拟结果和假设。
