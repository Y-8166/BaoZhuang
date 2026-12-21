# 07 视觉风格库

> 定位：包装视觉风格的提取、归档与迁移，沿用 locked / adaptive 控制。

## 规划结构

```text
07-视觉风格库/
├─ 00-风格库索引.md      ← style_id 登记与证据状态
├─ 风格档案模板.md
└─ {style_id}/
   ├─ 风格档案.md
   ├─ 母版.zh.json
   └─ 中文自然语言母版.md
```

## 十个系统键

`style_identity / color_system / material_finish / typography / illustration_language / composition / texture / ornament_system / lighting / information_density`

每键分 **locked（锁定项）/ adaptive（可适配项）**；风格迁移不得改变结构与强制标注（见 00/04）。

## 纪律

- 风格 ID 用 kebab-case 并带版本，如 `oriental-gilt@v1`
- 档案须有来源案例与证据引用；无证据不预填
