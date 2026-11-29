# API密钥配置指南

## 一、豆包VL（必填）

### 用途
AI分析产品图片，自动生成电商提示词。

### 获取步骤
1. 访问 [火山引擎控制台](https://console.volcengine.com/)
2. 注册/登录账号
3. 进入"豆包大模型"服务
4. 创建应用，获取API Key
5. 复制API Key到程序设置中

### 注意事项
- 新用户有免费额度
- 建议选择"豆包VL"模型
- API Key格式：`ark-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`
- 当前使用模型：`doubao-seed-2-0-pro-260215` 或 `doubao-seed-2-0-lite-260428`

---

## 二、SynVow（推荐）

### 用途
AI图片生成服务，支持文生图和图生图。

### 获取步骤
1. 访问 [SynVow官网](https://synvow.com/)
2. 注册账号并登录
3. 进入"API密钥"页面
4. 创建新的API Key
5. 复制API Key到程序设置中

### 注意事项
- 支持多种图片尺寸和比例
- 生成速度快
- API Key格式：64位十六进制字符串
- 当前使用模型：`gpt-image-2-1k-2605`
- 使用异步 submit/poll 模式

---

## 三、T8Star（备选）

### 用途
OpenAI兼容的图片生成服务。

### 获取步骤
1. 访问 [T8Star官网](https://t8star.cn/)
2. 注册账号并登录
3. 进入"API管理"页面
4. 创建新的API Key
5. 复制API Key到程序设置中

### 注意事项
- 兼容OpenAI格式
- 支持多种模型
- API Key格式：`sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`
- 当前使用模型：`gpt-image-2`
- 使用异步 submit/poll 模式

---

## 四、T8Star URL（备选，更快）

### 用途
T8Star 的变体，图片先上传到 scdn.io CDN，再通过 URL 提交。

### 注意事项
- 与 T8Star 共用 API Key
- 图片上传到 `img.scdn.io` 后再提交
- 某些场景下速度更快

---

## 五、APImart（备选）

### 用途
另一个OpenAI兼容的图片生成服务。

### 获取步骤
1. 访问 [APImart官网](https://apimart.ai/)
2. 注册账号并登录
3. 进入"API密钥"页面
4. 创建新的API Key
5. 复制API Key到程序设置中

### 注意事项
- 支持多种AI模型
- 按量计费
- API Key格式：`sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`
- 当前使用模型：`gpt-image-2`
- 使用异步 submit/poll 模式
- 图片先上传到 APImart 自己的上传接口

---

## 六、配置建议

### 最小配置（推荐）
- 豆包VL API Key
- SynVow API Key

### 完整配置（备选）
- 豆包VL API Key
- SynVow API Key
- T8Star API Key
- T8Star URL API Key（可与 T8Star 共用）
- APImart API Key

### 配置优先级
1. 程序设置面板（推荐）
2. 环境变量
3. settings.json文件

---

## 七、常见问题

**Q: API Key无效怎么办？**  
A: 检查Key是否完整复制，注意前后空格。

**Q: 额度用完了怎么办？**  
A: 充值或切换到其他服务。

**Q: 多个服务有什么区别？**  
A: 生成效果略有差异，建议都试试找最适合自己产品的。

**Q: 应该选哪个生图引擎？**  
A: SynVow 速度较快且稳定，推荐首选。T8Star 和 APImart 作为备选。

---

**更新时间**：2026年5月19日
