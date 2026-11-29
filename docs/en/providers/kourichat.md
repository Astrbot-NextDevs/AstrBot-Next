# Connect to KouriChat (Kouri Ai)

Kouri Ai is a platform focused on low-cost, high-performance large model distribution. Every channel it uses comes from official sources.

## Configure a chat model

Register and log in to [Kouri Ai](https://api.kourichat.com/) and create a new API Key in the console. Save it for later use.

Open the AstrBot-Next WebUI, go to "Model Providers" → "Chat", click "Add", and pick `KouriChat` or `KouriChat Responses`.

| Provider | Interface | API Base URL |
| --- | --- | --- |
| `KouriChat` | OpenAI Chat Completions | `https://api.kourichat.com/v1` |
| `KouriChat Responses` | OpenAI Responses | `https://api.kourichat.com/v1` |

Both entries use the OpenAI-compatible endpoints of Kouri Ai. They differ in the endpoint the chat request is sent to: `/v1/chat/completions` and `/v1/responses` respectively.

Fill in the provider name and the `API Key`, confirm the `API Base URL`, and click "Save and Fetch Models". Click the `+` next to the model you need and confirm that it is enabled. You can also save the configuration first and then enter the exact model ID through "Custom Model". Use the "Test Model" button next to a configured model to check whether it works.

## Use the chat model

Open "Configuration", select the configuration profile you want to use, and under "AI" → "Models" set the "Chat Model" to the model you just added. Click "Save Configuration" in the bottom-right corner. This setting applies to the built-in AstrBot-Next AI.
