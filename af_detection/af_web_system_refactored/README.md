# 房颤检测 Web 系统（模块化版）

本版本基于你原来的 FastAPI + SQLite + HTML/CSS/JavaScript 项目重构，重点修改了三部分：

1. **账号与用户名分离**：登录使用 11 位数字账号和数字密码，系统内展示用户设置的用户名/昵称。
2. **社区功能增强**：用户可隐藏/删除自己的帖子；别人点赞或评论自己的帖子时，会生成通知。
3. **前后端模块化**：后端按 router/service/db/schema 拆分；前端按页面拆分为多个 HTML 和 JS 文件。

## 目录结构

```text
af_web_system_refactored/
├── main.py                    # FastAPI 入口，运行 uvicorn main:app
├── afdec.py                   # 房颤检测推理核心
├── model_service.py           # 模型延迟加载
├── app/
│   ├── core/config.py         # 路径配置
│   ├── db/database.py         # SQLite 表结构与迁移
│   ├── dependencies.py        # 登录依赖
│   ├── routers/               # 后端接口分模块
│   ├── schemas/               # Pydantic 入参模型
│   └── services/              # 业务逻辑
├── static/
│   ├── pages/                 # 一个前端页面一个 HTML 文件
│   ├── js/                    # 一个功能模块一个 JS 文件
│   └── css/style.css
├── models/best_model.pt
├── data/                      # 数据库运行后自动生成
└── uploads/
```

## 运行方法

```bash
pip install -r requirements.txt
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

浏览器访问：

```text
http://127.0.0.1:8000/
```

## 登录/注册规则

- 账号：必须是 11 位数字。
- 密码：必须是 6 位及以上数字。
- 用户名/昵称：登录后展示，可在个人中心修改。

## 社区功能

- 公开分享列表只展示未隐藏、未删除的帖子。
- “我的帖子管理”中可以隐藏、取消隐藏或删除自己的帖子。
- 他人点赞/评论你的帖子后，会在“通知”页生成记录。
