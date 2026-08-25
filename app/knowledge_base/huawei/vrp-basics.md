# Huawei VRP 基础命令

## 查看系统信息
- display version — 查看版本
- display current-configuration — 查看当前配置
- display interface brief — 查看接口摘要
- display ip interface brief — 查看接口 IP 摘要
- display vlan — 查看 VLAN 列表

## 进入视图
- system-view — 进入系统视图
- interface GigabitEthernet0/0/1 — 进入接口视图
- vlan 10 — 创建 VLAN 10
- quit — 返回上一级视图

## 配置接口
- ip address 192.168.1.1 24 — 配置 IP（VRP 支持前缀长度写法）
- undo shutdown — 启用接口
- description To-Core — 配置接口描述

## 配置 VLAN 接口划分
- interface GigabitEthernet0/0/1 — 进入接口
- port link-type access — 设为 access 模式
- port default vlan 10 — 划分到 VLAN 10

## 保存配置
- save — 保存配置（会提示确认）
- display saved-configuration — 查看已保存配置

## 排障常用
- display logbuffer — 查看日志
- ping <ip> — 连通性测试
- tracert <ip> — 路由跟踪
- display arp — 查看 ARP 表