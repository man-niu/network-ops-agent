# Cisco IOS 基础命令

## 查看系统信息
- show version — 查看 IOS 版本、运行时间、硬件信息
- show running-config — 查看当前运行配置
- show startup-config — 查看启动配置
- show interfaces — 查看所有接口状态
- show ip interface brief — 查看接口 IP 汇总

## 进入特权/配置模式
- enable — 进入特权模式
- configure terminal — 进入全局配置模式
- interface GigabitEthernet0/1 — 进入接口配置模式

## 配置 VLAN
- vlan 10 — 创建 VLAN 10 并进入 VLAN 配置模式
- name sales — 为 VLAN 命名
- interface FastEthernet0/1 — 进入接口
- switchport mode access — 设为 access 模式
- switchport access vlan 10 — 划分到 VLAN 10

## 配置端口镜像
- monitor session 1 source interface Gi0/1 — 指定镜像源接口
- monitor session 1 destination interface Gi0/2 — 指定镜像目的接口

## 保存配置
- copy running-config startup-config — 保存配置到启动配置
- write — 保存配置的简写

## 排障常用
- show logging — 查看日志
- ping <ip> — 测试连通性
- traceroute <ip> — 跟踪路由
- show arp — 查看 ARP 表