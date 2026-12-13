# 設計

## 決策 1：整體命中對齊（align）
- 輸入：整體 JSON 判定的 `Span`；`serialize()` 給每列內容的碼位表 `offsets`（含首尾）。
- 對每列取 `[max(start, offsets[0]), min(end, offsets[-1]))`，非空者 start 往下擴到 `bisect_right-1`、end 往上擴到 `bisect_left`；空交集（純框架）丟棄。
- 跨多列的命中（如 PASSWORD 吃到 JSON 結尾）分拆到每列各自遮——比原本「拋例外→高危」寬，比「只遮起點列」保守。
- 證偽：`test_project_widens_partial_hits_and_drops_framing_only_hits`；逐列不對齊仍拋例外：`test_project_still_rejects_misaligned_row_spans`。

## 決策 2：整體判定不套名單字面值
- `aggregate_rules(rules) = RuleSet(allow=rules.allow, available=rules.available)`，首判與覆寫重算兩處同用。
- 依據：`propagated()` 已把全部輪次的標記字面值傳到每列，`classify()` 逐列以 `find_loose` 同口徑比對；名單詞跨兩列只可能在詞本身含 JSON 框架字元時發生。
- 名單讀不出（`available=False`）時逐列已判 `RULES_UNAVAILABLE`，不受影響。
- MASK_ALL 整列遮罩：原由整體判定 BLOCK 標示交疊的列整列遮；整體不再比對字面值後，改把逐列判定帶 `USER_MARK`／`DENY_LIST` 紅色標示的列併入 `whole`（實作輪紅隊 M-1：未補此條時，歷史列「代號 Falcon 收購案 細節」只遮 Falcon、其餘原文出境，比修正前少遮）。證偽：`test_mask_all_still_masks_whole_rows_hit_by_list_or_mark_literal`（拿掉即 2 failed）。
- 證偽：`test_deny_list_word_in_content_still_blocks`、`test_mask_list_word_in_history_content_still_masked`（內容命中仍遮／仍擋）。

## 零出境負例
既有 `test_any_history_fault_zero_cloud`、`test_egress_failclosed` 全綠未改；本卡未新增任何「失敗時放行」路徑，`project()` 其餘拋例外分支保留。

## followup（主人 @yue083139）
- 紅隊 m-1：整體判定不再於字面值紅色時提前定案，多一次本地模型呼叫並可能把模型類別併入首判，類別不穩時覆寫可能 409 `OVERRIDE_STALE`（仍零出境）。

## 變異實錄
- 只回退決策 2：`test_context_projection.py` 9 failed。
- 只回退決策 1：6 failed。
