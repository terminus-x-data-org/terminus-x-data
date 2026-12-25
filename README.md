# Terminus X Data

Terminus X 的自有数据管道：GitHub Action 定时抓取公开交通数据，生成静态 JSON，App 直接拉取。

## 数据源
- 口岸轮候：香港入境事务处官方 JSON（拥挤等级码 0/1/2，99 为暂停）
- 澳门线路/站点索引：澳门交通事务局 DSAT 接口（92 条线路，含 staCode）
- 澳门巴士实时 ETA：DSAT collection/info 按站查询，App 按需直查，
  不进静态管道（全城逐站抓不现实）；stopCounts 为站数口径，无分钟数

## 结构
- `scripts/fetch.py` 抓取脚本
- `.github/workflows/fetch.yml` 定时任务（15 错峰拼分钟级更新口岸数据）
- `data/port.json` 口岸轮候（App 拉取）
- `data/macau-routes.json` 澳门线路/站点索引（App 拉取或随包内置）

## 说明
数据来自官方公开接口，经自有管道缓存，延迟约 1-2 分钟。
