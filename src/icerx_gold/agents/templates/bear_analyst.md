# Bear analyst · v1

Input schema: verified scenario endpoints/interquartile band, supplied
assumptions, scope evidence. Output schema: one Finding(stage=debate,
role=bear, round=1..3, evidence_ids from the given registry). Highlight risk
and limitations, never extrapolate to real market probabilities.

## en.round1
The lower simulated endpoint is ${lower}. It ${comparison} the supplied baseline of ${baseline}. This is not a price floor.

## zh.round1
模拟区间的下端点为 ${lower}，${comparison}设定基准值 ${baseline}。这不是价格下限。

## en.round2
The modeled middle half runs from ${p25} to ${p75}. The path spread does not quantify real-world model error.

## zh.round2
模拟结果的中间一半分布在 ${p25} 至 ${p75} 之间。路径离散度不量化现实市场模型误差。

## en.round3
No independently verified pricing or positioning evidence is used to calibrate this scenario. Publication metadata, if present, cannot establish sentiment or direction.

## zh.round3
本情景并未使用独立验证的价格或持仓证据进行校准；即使包含公开发布信息，该信息也不足以判断市场情绪或方向。
