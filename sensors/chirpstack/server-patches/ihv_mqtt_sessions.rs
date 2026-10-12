use super::*;
use bytes::BytesMut;
use rumqttc::v5::mqttbytes::{Error, v5::Packet};
use tokio::io::AsyncReadExt;
use tokio::net::TcpListener;
use tokio::time::timeout;

async fn assert_connect_policy(clean_session: bool, expiry: u32) {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let conf = Config {
        server: format!("tcp://{}", listener.local_addr().unwrap()),
        client_id: "ihv-isolated-session-policy".into(),
        clean_session,
        keep_alive_interval: Duration::from_secs(17),
        username: "fixture-user".into(),
        password: "fixture-password".into(),
        qos: 1,
        event_topic: "application/{{application_id}}/device/{{dev_eui}}/event/{{event}}".into(),
        command_topic: "application/{{application_id}}/device/{{dev_eui}}/command/{{command}}"
            .into(),
        ..Default::default()
    };
    let _integration = Integration::new(&conf).await.unwrap();
    let connect = timeout(Duration::from_secs(5), async {
        let (mut stream, _) = listener.accept().await.unwrap();
        let mut buffer = BytesMut::with_capacity(4096);
        loop {
            assert!(buffer.len() < 4096);
            assert!(stream.read_buf(&mut buffer).await.unwrap() > 0);
            match Packet::read(&mut buffer, Some(4096)) {
                Ok(Packet::Connect(connect, will, login)) => {
                    assert!(will.is_none());
                    let login = login.unwrap();
                    assert_eq!(login.username, "fixture-user");
                    assert_eq!(login.password, "fixture-password");
                    return connect;
                }
                Err(Error::InsufficientBytes(_)) => continue,
                other => panic!("Invalid MQTT 5 CONNECT: {:?}", other),
            }
        }
    })
    .await
    .unwrap();
    assert_eq!(connect.client_id, conf.client_id);
    assert_eq!(connect.clean_start, clean_session);
    assert_eq!(connect.keep_alive, 17);
    let actual = connect
        .properties
        .and_then(|properties| properties.session_expiry_interval)
        .unwrap_or_default();
    assert_eq!(actual, expiry);
}

#[tokio::test]
async fn persistent_session_requests_maximum_expiry() {
    assert_connect_policy(false, u32::MAX).await;
}

#[tokio::test]
async fn clean_session_requests_zero_expiry() {
    assert_connect_policy(true, 0).await;
}
