# 06: 文案编辑、多版本与持久化

**What to build:** 生成的文案可以直接编辑，保存时重新校验并写入 SQLite，刷新页面后仍可找回。重新生成会在同一份事实清单下产生新版本，可在历史列表中切换。文案可一键复制；存在未核实事实时需要先勾选人工确认。提供清空历史以便演示重置。

**Blocked by:** 05

**Status:** done

- [x] 编辑保存后重新校验：把"第二件半价"改成事实清单里没有的"5 折"，状态变为 `needs_review`
- [x] 草稿列表、详情、删除、清空接口可用；数据落在新进程重启后仍在
- [x] 重新生成沿用原事实清单，生成同 lineage 的新版本
- [x] 复制成功有反馈；`needs_review` 且未确认时复制按钮不可用
- [x] 前端交互测试覆盖：编辑保存与校验状态、重新生成、复制、切换版本

## 怎么工作的

1. **生成即存档**：`POST /api/marketing/generate` 生成后把结果作为新草稿的第 1 版写进 SQLite，返回 `id / lineage_id / version`。所以刷新页面能找回刚生成的稿子（见 D-38）。
2. **编辑保存**：文案在黄油纸上直接编辑；改动后校验区显示"待保存后校验"。点"保存"走 `PATCH /drafts/{id}`，后端用该草稿**保存的事实清单**重新校验，把新正文、状态与问题一起落库。手动改过就不再算模型自动修正（`repaired` 复位）。
3. **重新生成**：`POST /drafts/{id}/regenerate` 用草稿里的事实清单（商品名、价格、卖点、优惠、时间、场景/语气/篇幅）再生成一次，在同一 `lineage_id` 下追加下一个版本。前端"历史版本"里可来回切换。
4. **复制**：按钮把当前正文写入剪贴板，气泡提示"已复制"。`needs_review` 且尚未勾选"我已逐项核对价格和优惠"时，复制按钮不可用。
5. **清空历史**：先二次确认，再 `DELETE /drafts` 清空；用于演示重置。

## 数据模型

一条草稿一行（`marketing_drafts`）：`id / lineage_id / version / scene / tone / length / facts(JSON) / text / status / issues(JSON) / repaired / created_at / updated_at`，`(lineage_id, version)` 唯一。

- 生成 → 新 `lineage_id`、`version = 1`。
- 重新生成 → 同一 `lineage_id`、`version = max+1`。
- 编辑 → 改当前行正文并重新校验，版本号不变（不是"再写一版"）。

## 接口

| 方法   | 路径                                  | 说明                             |
| ------ | ------------------------------------- | -------------------------------- |
| POST   | `/api/marketing/generate`             | 生成文案并作为新草稿第 1 版保存  |
| GET    | `/api/marketing/drafts`               | 草稿历史（新→旧，可按 lineage 过滤） |
| GET    | `/api/marketing/drafts/{id}`          | 草稿详情（含正文、校验、事实）   |
| PATCH  | `/api/marketing/drafts/{id}`          | 保存编辑内容并重新校验           |
| POST   | `/api/marketing/drafts/{id}/regenerate` | 用原事实清单生成下一个版本     |
| DELETE | `/api/marketing/drafts/{id}`          | 删除某个版本                     |
| DELETE | `/api/marketing/drafts`               | 清空全部草稿（演示重置）         |

草稿不存在一律 404（`not_found`）；编辑正文为空 → 422，指出字段 `text`。

## 已知局限

- **编辑只改正文，不改事实清单。** 想换价格/优惠应回左边重新生成，得到一条新 lineage。这是有意的：版本之间共享同一事实清单才有可比性（D-40）。
- **每份草稿打开即"当前"**，没有"另存为"。演示规模下，一个需求一条 lineage 足够。
- **SQLite 每次操作开一个连接**，对演示足够；真实并发需要连接池或单写者模型。
- **复制依赖安全上下文**：`navigator.clipboard` 只在 https / localhost 可用。不可用时回退到已废弃的 `execCommand`，最后才提示失败。
- 校验器的语义边界同 ticket 05：只做字面核对。

## 测试

- 后端 18 项新增：草稿接口 13（生成即存、跨应用重启、编辑重新校验、版本、删除、清空、404、空正文 422、预览截断等）、仓库单元 5。
- 前端 18 项（`MarketingPage.test.tsx`），其中新增：编辑保存与"待保存后校验"、重新生成并出现新版本、切换历史版本、复制成功与 `execCommand` 回退、清空历史、刷新找回最近草稿。
- 冒烟脚本新增 1 项：真实进程里生成 → 编辑成 `needs_review` → 重新生成第 2 版 → 历史两条 → 清空后为空。
