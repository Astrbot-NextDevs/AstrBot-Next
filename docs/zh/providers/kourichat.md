# 接入 KouriChat（Kouri Ai）

Kouri Ai 是一家专注于低价、高性能大模型分发的平台。平台所采用的渠道均为官方渠道。

## 配置对话模型

注册并登录 [Kouri Ai](https://api.kourichat.com/) ，在控制台创建一个新的 API Key，留存备用。

进入 AstrBot-Next WebUI 的「模型提供商」→「对话」，点击「新增」，选择 `KouriChat` 或 `KouriChat Responses`。

| 提供商 | 接口 | API Base URL |
| --- | --- | --- |
| `KouriChat` | OpenAI Chat Completions | `https://api.kourichat.com/v1` |
| `KouriChat Responses` | OpenAI Responses | `https://api.kourichat.com/v1` |

两者都使用 Kouri Ai 的 OpenAI 兼容接口，区别在于对话请求分别发往 `/v1/chat/completions` 与 `/v1/responses`。

填写提供商名称和 `API Key`，确认 `API Base URL`，点击「保存并获取模型」。在模型列表中点击所需模型右侧的 `+`，确认模型已启用；也可先「保存配置」，再通过「自定义模型」填写准确的模型 ID。点击已配置模型旁的「测试模型」按钮可检查是否可用。

## 应用对话模型

进入「配置文件」，选择要使用的配置文件，在「AI」→「模型」中将「对话模型」设为刚添加的模型，点击右下角「保存配置」。此项用于 AstrBot-Next 内置 AI。
