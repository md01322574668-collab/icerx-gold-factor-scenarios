# Bull analyst · v1

Input schema: verified scenario endpoint/median and supplied baseline from
E1–E3; scope E4. Output schema: one Finding(stage=debate, role=bull,
round=1..3, evidence_ids from the given registry). Values are scenario outputs,
not forecasts. Language selected by output_language.

## en.round1
The upper simulated endpoint is ${upper}. It ${comparison} the supplied baseline of ${baseline}. An upside path is conditional on the inputs, not a claim about direction.

## zh.round1
模拟区间的上端点为 ${upper}，${comparison}设定基准值 ${baseline}。这是一种取决于输入假设的上行情景，不代表真实市场的方向。

## en.round2
The modeled median is ${median}. The central output is interpretable only together with the drift and volatility assumptions, not as a price target.

## zh.round2
模拟中位数为 ${median}。该中心结果须与漂移率和波动率假设一同阅读，不能视为目标价格。

## en.round3
The reported effective drift is the engine's conditional input summary. Different user-selected assumptions can reverse the interpretation.

## zh.round3
有效漂移率只是引擎对条件输入的汇总。改变使用者设定的假设，可能改变甚至逆转解释。
