"""Token totals and cost. Prices are configuration, labelled illustrative, and are not an Azure price list."""


def total_tokens(prompt_tokens: int, completion_tokens: int) -> int:
    return prompt_tokens + completion_tokens


def cost_usd(
    prompt_tokens: int,
    completion_tokens: int,
    price_prompt_per_1k: float,
    price_completion_per_1k: float,
) -> float:
    cost = (
        prompt_tokens / 1000 * price_prompt_per_1k
        + completion_tokens / 1000 * price_completion_per_1k
    )
    return round(cost, 8)
