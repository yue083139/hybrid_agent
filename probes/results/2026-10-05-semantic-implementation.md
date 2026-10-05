# 單向語意訊號實作驗證

負責人2026-10-05回覆「批准新提案」，包含契約SEMANTIC_RULE新增。
提案架構ec7cd4f定點回驗CLEARED；紅隊提案CLEARED。
正式實作前：gateway新增驗收11 failed、8 passed；前端原因碼1 failed。
實作後：新增gateway20 passed、前端原因碼1 passed。
規則移除變異：8 failed、11 deselected，退出1；原檔還原後20 passed。
首次gate-pr因磁碟空間不足退出1；清理自建8B候選模型快取後，重跑退出0。
最終gate-pr：gateway161 passed、ops67 passed、前端17 passed，繁中／憑證／規範同步零問題，OpenSpec9 passed。
8B＋原格式提示＋本地規則、q8_0快取候選：27筆23正確、CLASSIFIER_UNAVAILABLE3筆、P95=30.007482秒，不採用。
正式規則與固定原型PATTERNS完全相同，正式實作重算26/26。
完整180筆180/180、退出1；高危召回94.85%、原文敏感SAFE4、殘留放行1、遮罩可出境76.67%。英文敏感SAFE0、短文P95=2.010秒、單塊P95=3.569秒。實作雙通道CLEARED，完整驗收仍紅，不採用。
