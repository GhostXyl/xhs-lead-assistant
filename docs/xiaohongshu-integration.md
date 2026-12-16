# 小红书官方接入核查记录

## 已从官方公开文档确认

来源：

- [商业开放平台文档中心](https://ad-market.xiaohongshu.com/docs-center)
- [私信三方 Scope](https://ad-market.xiaohongshu.com/docs-center?bizType=945&articleId=4437)
- [私信三方授权流程](https://ad-market.xiaohongshu.com/docs-center?bizType=945&articleId=2603)
- [刷新 Token](https://ad-market.xiaohongshu.com/docs-center?bizType=945&articleId=4808)
- [三方服务商/品牌自研 IM 入驻流程](https://ad-market.xiaohongshu.com/docs-center?bizType=945&articleId=3754)

已确认：

- 私信三方服务 Scope：`third_im`。
- 官方入驻示例还使用留资推送 Scope：`three_im_leads_push`，实际是否获批需在企业后台确认。
- 授权地址：`https://ad-market.xiaohongshu.com/auth`，参数为 `appId`、`scope`、`redirectUri`、`state`。
- 刷新 Token：`POST https://adapi.xiaohongshu.com/api/open/oauth2/refresh_token`，JSON 字段为 `app_id`、`secret`、`refresh_token`。
- 刷新响应含 `access_token`、`refresh_token` 及各自剩余有效秒数。
- “意向评论”是单独能力，公开入驻文档说明需满足消耗门槛；不能据此推断可以读取全站任意评论。
- 品牌自研自用 IM 有年框、隐私政策、数据安全等入驻要求；三方服务商也有相应资质与客户规模要求。
- AI 客服接入需要按官方要求准备至少 200 个评估对话样本，并接受后续抽检。

## 尚待企业授权后确认

官方“三方客服接口文档”跳转至企业微信文档后要求登录，因此以下事项仍不能编码猜定：

- 首次 `auth_code` 换取 Token 的准确 URL 和请求/响应字段；
- 私信、意向评论、留资事件的回调 URL、验签字段和消息结构；
- 发送消息 URL、会话窗口、频率限制和错误码；
- 意向评论覆盖的账号、广告笔记或其他笔记范围；
- 测试账号、Beta 应用和白名单配置方式。

## 实施边界

1. 只接入企业账号、广告账号或服务商明确授权的范围。
2. 意向评论只进入人工审核，不自动形成陌生私信任务。
3. 用户主动私信或明确授权后才进入相应接待流程。
4. 真实 Secret 和 Token 不进入 Git、聊天、日志或审计详情；生产使用 KMS/密钥管理。
5. 取得字段级文档后，再实现正式 Channel Adapter 和脱敏契约样例。
