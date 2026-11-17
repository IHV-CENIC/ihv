//! Preserve MQTT reception order through concurrent deduplication for each DevAddr.
use std::collections::HashMap;
use std::future::Future;
use std::pin::Pin;
use std::sync::{Arc, LazyLock, Mutex, Weak};
use std::task::{Context, Poll, Waker};

use chirpstack_api::gw;
use prost::Message;
use tokio::sync::{Mutex as AsyncMutex, OwnedMutexGuard};

// Duplicate copies share the earliest reservation even if another copy wins Redis election.
type FrameKey = (String, Vec<u8>, Vec<u8>);
type Pending = Pin<Box<dyn Future<Output = OwnedMutexGuard<()>> + Send>>;
enum Ticket {
    Ready(OwnedMutexGuard<()>),
    Pending(Pending),
}
#[derive(Default)]
struct Registry {
    addresses: HashMap<[u8; 4], Weak<AsyncMutex<()>>>,
    frames: HashMap<FrameKey, Weak<ReceptionOrder>>,
}
static REGISTRY: LazyLock<Mutex<Registry>> = LazyLock::new(Default::default);

pub struct ReceptionOrder {
    ticket: Mutex<Option<Ticket>>,
}
impl ReceptionOrder {
    pub async fn acquire(&self) -> Option<OwnedMutexGuard<()>> {
        let ticket = self.ticket.lock().unwrap().take()?;
        Some(match ticket {
            Ticket::Ready(guard) => guard,
            Ticket::Pending(pending) => pending.await,
        })
    }
}

/// Reserve FIFO position synchronously before spawning concurrent deduplication work.
/// The one initial poll registers the mutex waiter; it never waits on external work.
pub fn reserve(region: &str, event: &gw::UplinkFrame) -> Option<Arc<ReceptionOrder>> {
    let phy = &event.phy_payload;
    if phy.len() < 8 || !matches!(phy[0] >> 5, 2 | 4) {
        return None;
    }
    let address: [u8; 4] = phy[1..5].try_into().unwrap();
    let key = (
        region.to_owned(),
        phy.clone(),
        event
            .tx_info
            .as_ref()
            .map(Message::encode_to_vec)
            .unwrap_or_default(),
    );
    let mut registry = REGISTRY.lock().unwrap();
    registry.frames.retain(|_, value| value.strong_count() > 0);
    registry
        .addresses
        .retain(|_, value| value.strong_count() > 0);
    if let Some(order) = registry.frames.get(&key).and_then(Weak::upgrade) {
        return Some(order);
    }
    let mutex = registry
        .addresses
        .get(&address)
        .and_then(Weak::upgrade)
        .unwrap_or_else(|| {
            let mutex = Arc::new(AsyncMutex::new(()));
            registry.addresses.insert(address, Arc::downgrade(&mutex));
            mutex
        });
    let mut pending = Box::pin(mutex.lock_owned());
    let mut context = Context::from_waker(Waker::noop());
    let ticket = match pending.as_mut().poll(&mut context) {
        Poll::Ready(guard) => Ticket::Ready(guard),
        Poll::Pending => Ticket::Pending(pending),
    };
    let order = Arc::new(ReceptionOrder {
        ticket: Mutex::new(Some(ticket)),
    });
    registry.frames.insert(key, Arc::downgrade(&order));
    Some(order)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;
    use tokio::time::timeout;

    fn frame(address: u32, counter: u16) -> gw::UplinkFrame {
        let mut phy = vec![0x40];
        phy.extend(address.to_le_bytes());
        phy.push(0);
        phy.extend(counter.to_le_bytes());
        gw::UplinkFrame {
            phy_payload: phy,
            ..Default::default()
        }
    }
    #[tokio::test]
    async fn reverse_collector_readiness_preserves_reception_order() {
        let orders: Vec<_> = (1..=7)
            .map(|n| (n, reserve("test", &frame(101, n)).unwrap()))
            .collect();
        let accepted = Arc::new(Mutex::new(Vec::new()));
        let mut tasks = Vec::new();
        for (n, order) in orders.into_iter().rev() {
            let accepted = accepted.clone();
            tasks.push(tokio::spawn(async move {
                let _guard = order.acquire().await.unwrap();
                accepted.lock().unwrap().push(n);
            }));
        }
        for task in tasks {
            timeout(Duration::from_secs(2), task)
                .await
                .unwrap()
                .unwrap();
        }
        assert_eq!(*accepted.lock().unwrap(), vec![1, 2, 3, 4, 5, 6, 7]);
    }
    #[tokio::test]
    async fn later_duplicate_winner_keeps_earliest_position() {
        let first = reserve("test", &frame(102, 1)).unwrap();
        let second = reserve("test", &frame(102, 2)).unwrap();
        let duplicate = reserve("test", &frame(102, 1)).unwrap();
        assert!(Arc::ptr_eq(&first, &duplicate));
        drop(first);
        let accepted = Arc::new(Mutex::new(Vec::new()));
        let other = accepted.clone();
        let task = tokio::spawn(async move {
            let _guard = second.acquire().await.unwrap();
            other.lock().unwrap().push(2);
        });
        {
            let _guard = duplicate.acquire().await.unwrap();
            accepted.lock().unwrap().push(1);
        }
        timeout(Duration::from_secs(2), task)
            .await
            .unwrap()
            .unwrap();
        assert_eq!(*accepted.lock().unwrap(), vec![1, 2]);
        assert!(duplicate.acquire().await.is_none());
    }
    #[tokio::test]
    async fn independent_addresses_and_cancelled_reservations_do_not_block() {
        let first = reserve("test", &frame(103, 1)).unwrap();
        let cancelled = reserve("test", &frame(103, 2)).unwrap();
        let last = reserve("test", &frame(103, 3)).unwrap();
        let independent = reserve("test", &frame(104, 1)).unwrap();
        let _guard = timeout(Duration::from_millis(100), independent.acquire())
            .await
            .unwrap()
            .unwrap();
        drop(cancelled);
        drop(first);
        let _last_guard = timeout(Duration::from_millis(100), last.acquire())
            .await
            .unwrap()
            .unwrap();
    }
    #[test]
    fn joins_and_truncated_packets_do_not_reserve_device_positions() {
        assert!(reserve("test", &gw::UplinkFrame::default()).is_none());
        let mut join = frame(105, 1);
        join.phy_payload[0] = 0;
        assert!(reserve("test", &join).is_none());
    }
}
