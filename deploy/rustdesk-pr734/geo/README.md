# hbbs 按双方 IP 分配中继

适用于上级目录固定的 RustDesk Server PR #734。这个可选补丁只改变 hbbs 协商时给出的中继建议，不迁移已有连接，不改变 P2P、密钥交换或客户端授权。RustDesk 相关补丁沿用上游许可。

| 条件 | 建议地址 |
|---|---|
| 双方均命中 APNIC CN 地址段，且本机 TCP 31117 可连接 | CN_RELAY，例如 desk.example.org:31117 |
| 其他情况，包括地址库无效、本机检查失败、CN_RELAY 未设置 | 上游原有 -r 逻辑，例如 relay.example.org:32117 |

仅给 -r 配置一个跨境入口。该域名可以按地区解析到不同代理，但同一会话最终必须在同一个 hbbr 配对。不要将两个独立 hbbr 放进轮询列表。客户端 Relay 留空以接受建议，被控端手动覆盖可能改变最终地址。

## 构建与测试

按[基线说明](../README.md)准备固定源码、子模块、SQLx 编译输入、vendor-git、离线 Cargo 配置和缓存。只使用上游编译样本，不使用生产数据。以下命令在本目录运行，需要 Bash、Python 3、patch 和支持 linux/amd64 的 Docker Buildx。

```bash
export PR734_SRC=/absolute/path/to/prepared-pr734
export CARGO_REGISTRY=/absolute/path/to/cargo/registry
./build.sh geo-20261230
./refresh.sh
# 首次生成时核对 APNIC 日期、记录数与来源，再启用
mv cn.candidate cn.txt
./test.sh geo-20261230
```

构建脚本只修改临时副本。测试在隔离网络中模拟 TCP 监听，覆盖地址组合、IPv4 映射、注册、打洞、中继应答和请求转发、手动覆盖、检测失败与恢复、损坏的地址库以及禁用状态。测试使用 python:3.13-alpine。可选的真实 hbbr 配对探针需要自己的服务地址和公钥。

```bash
python3 hbbr_probe.py --key-file /path/to/id_ed25519.pub desk.example.org:31117 relay.example.org:32117
```

## 部署与回退

将 compose.example.yml 的示例域名替换为实际域名。基于既有 host 网络和同机 hbbr，将它作为第三份 Compose 文件叠加在原项目和 PR #734 配置之后。地址表放在第一份 Compose 文件所在目录下的 geo/cn.txt。先备份配置、数据库与身份文件，保留旧镜像，确认本机和外部均能连通 31117。仅重建 hbbs，注册及新建连接会短暂中断。

```bash
# 在部署主机运行，按实际情况调整项目名、路径
docker compose -p rustdesk -f compose.yml -f pr734.yml -f geo.yml config -q &&
docker compose -p rustdesk -f compose.yml -f pr734.yml -f geo.yml up -d --no-deps --pull never hbbs
printf 'tg 223.5.5.5 119.29.29.29\n' | nc -w 2 127.0.0.1 31115
printf 'tg 223.5.5.5 192.0.2.1\n' | nc -w 2 127.0.0.1 31115
```

预期依次返回 31117 和 32117。控制台只应本机可达。tg 会产生日志，不能以日志条数统计真实会话。回退时去掉第三份文件，用部署前包含原 -r 参数的配置和镜像仅重建 hbbs。不要删除数据卷或重置密钥。

## 运维边界

- [APNIC 分配数据](https://ftp.apnic.net/stats/apnic/delegated-apnic-latest)只近似反映网络出口归属。代理、漫游及地址转让可能影响分类。地址表不入库，refresh.sh 仅产生候选文件。更新时人工审查差异，重新跑测试，原子替换地址表并强制重建 hbbs 以刷新挂载和内存。
- 健康检查固定为 127.0.0.1:31117，每 15 秒探测一次，超时 2 秒。它不检测公网防火墙、DNS、密钥或中继带宽。跨境入口仍可能不可用。
