# 法规、标准原文资料索引

归属 [09 法规与标准库](../README.md)。2026-12-22 收到五份 PDF，已实际核查文件身份、页数、字节与 SHA-256，并与现有 STD ID 和官方来源绑定。原始文件保持不改、不重命名；本目录保存可复核的公开入口和[资料登记 CSV](资料登记.csv)，不另设一套法规 ID。

| STD | 资料 | 官方来源及当前用途 |
| --- | --- | --- |
| STD-0005 | 《食品标识监督管理办法》实施问答（2026-08-28） | [总局原文](https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/spscs/art/2026/art_9a2980ad60f7459aab4d6f5b9902767b.html)，政策解读，不是独立新增规章；同步新规 |
| STD-0003 | GB 7718-2025 预包装食品标签通则 | [政府公开 PDF](https://www.dhms.gov.cn/jdj/Attach/2506/074V6Z9BN825063011415135B3A489.pdf)，2027-03-16 实施，生产日期决定适用版本 |
| STD-0005 | 总局令第100号《食品标识监督管理办法》 | [发布页](https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/fgs/art/2025/art_4edcff1e8d894890a012aac1e974c1ff.html) · [官方 PDF](https://www.samr.gov.cn/cms_files/filemanager/1647978232/attach/20253/ed58300458664454a1609c74355cb725.pdf)，2027-03-16 施行 |
| STD-0013 | GB/T 10346-2023 白酒检验规则和标志、包装、运输、贮存 | [国家标准公开入口](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=FFD83D098BB35C88C24D26967B3A739A)，2024-10-01 起实施，推荐性现行标准 |
| STD-0014 | GB 12904-1998 商品条码 | [官方替代关系](https://std.samr.gov.cn/gb/search/gbDetailed?id=71F772D792AED3A7E05397BE0A0AB82A)，历史版本：1998 → 2003 → [2008 现行版 STD-0007](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=9C175C9D2B3C631B03D94E0887188B1A) |

**归档边界**：仓库 `.gitattributes` 将所有 PDF 指定 Git LFS。此次公开仓只同步官方原文入口及源文件完整性指纹，原始 PDF 仍保留在用户私人资料中；未生成空 LFS 指针或用普通 Git 绕过 PDF 规则。有版权声明的 GB/T 10346 出版扫描件、涉及采标且已废止的 GB 12904-1998 扫描件，不直接公开复制。GB 12904-1998 来件缺封面，实施日期未由权威来源独立确认，记待核；不引用其尺寸作为新条码设计参数。

进行项目审查时调用 [白酒标签、标志与包装核验](../白酒标签与包装专项核验.md)，并按真实产品、生产日期、销售单元、执行标准、包装物和人审证据落实。官方链接可更新，保留 SHA-256 及旧文件的历史记录，不把版本替代关系抹去。
