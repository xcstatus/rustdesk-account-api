use hbb_common::{log, tokio};
use std::{
    net::IpAddr,
    sync::{
        atomic::{AtomicBool, Ordering},
        OnceLock,
    },
    time::Duration,
};
struct Policy {
    relay: String,
    ranges: Vec<(IpAddr, IpAddr)>,
    healthy: AtomicBool,
}
static POLICY: OnceLock<Policy> = OnceLock::new();

fn parse(s: &str) -> Option<Vec<(IpAddr, IpAddr)>> {
    let mut v = Vec::new();
    let mut n4 = 0;
    for line in s.lines() {
        let (a, b) = line.split_once(' ')?;
        let (a, b) = (a.parse::<IpAddr>().ok()?, b.parse::<IpAddr>().ok()?);
        if a > b || a.is_ipv4() != b.is_ipv4() || v.last().is_some_and(|&(_, end)| end >= a) {
            return None;
        }
        if a.is_ipv4() {
            n4 += 1
        }
        v.push((a, b));
    }
    (n4 >= 1000 && v.len() - n4 >= 1000).then_some(v)
}
impl Policy {
    fn cn(&self, ip: IpAddr) -> bool {
        let ip = ip.to_canonical();
        let i = self.ranges.partition_point(|&(_, last)| last < ip);
        self.ranges.get(i).is_some_and(|&(first, _)| first <= ip)
    }
    async fn check(&self) {
        let ok = matches!(
            tokio::time::timeout(
                Duration::from_secs(2),
                tokio::net::TcpStream::connect("127.0.0.1:31117")
            )
            .await,
            Ok(Ok(_))
        );
        if self.healthy.swap(ok, Ordering::Relaxed) != ok {
            log::info!("relay-cn local TCP ready={}", ok);
        }
    }
}
pub(super) async fn init() {
    let Ok(relay) = std::env::var("CN_RELAY") else {
        return;
    };
    if relay.is_empty() {
        return;
    }
    let Some(ranges) = std::fs::read_to_string("/etc/rustdesk/cn.txt")
        .ok()
        .and_then(|s| parse(&s))
    else {
        log::error!("relay-cn invalid address file, using original relay");
        return;
    };
    log::info!("relay-cn ranges={} target={}", ranges.len(), relay);
    let policy = POLICY.get_or_init(|| Policy {
        relay,
        ranges,
        healthy: AtomicBool::new(false),
    });
    policy.check().await;
    tokio::spawn(async move {
        loop {
            tokio::time::sleep(Duration::from_secs(15)).await;
            policy.check().await;
        }
    });
}
pub(super) fn select(a: IpAddr, b: IpAddr) -> Option<String> {
    let p = POLICY.get()?;
    let (ca, cb) = (p.cn(a), p.cn(b));
    let domestic = ca && cb && p.healthy.load(Ordering::Relaxed);
    log::info!(
        "relay-cn a_cn={} b_cn={} route={}",
        ca,
        cb,
        if domestic { "local" } else { "default" }
    );
    domestic.then(|| p.relay.clone())
}
