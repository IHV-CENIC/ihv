use lrwn::{MACCommand, MACCommandSet};

#[test]
fn captured_se0x_status_roundtrip() {
    for raw_margin in 0u8..=255 {
        let mut commands = MACCommandSet::from_slice(&[0x06, 0xfe, raw_margin]);
        commands.decode_from_raw(true).unwrap();
        let expected = ((raw_margin & 0x3f) as i8) << 2 >> 2;
        match &commands[0] {
            MACCommand::DevStatusAns(value) => assert_eq!(value.margin, expected),
            other => panic!("Unexpected command: {:?}", other),
        }
        assert_eq!(commands.to_vec().unwrap(), vec![0x06, 0xfe, raw_margin & 0x3f]);
    }
}

#[test]
fn authenticate_original_bytes_before_decoding_reserved_bits() {
    use lrwn::{AES128Key, MACVersion, PhyPayload};
    let bytes = hex::decode("403da2aa018323ad06fefd0298668f2715cadb5f524c1d529a3888876ac7feff432cebd7371bed425cd2cc4d5b").unwrap();
    let key = AES128Key::from_bytes([7; 16]);
    let mut original = PhyPayload::from_slice(&bytes).unwrap();
    original.set_uplink_data_mic(MACVersion::LoRaWAN1_0, 0, 0, 0, &key, &key).unwrap();
    let authenticated = original.to_vec().unwrap();
    let mut received = PhyPayload::from_slice(&authenticated).unwrap();
    assert!(received.validate_uplink_data_mic(MACVersion::LoRaWAN1_0, 0, 0, 0, &key, &key).unwrap());
    received.decode_f_opts_to_mac_commands().unwrap();
    assert!(received.to_vec().is_ok());
    let mut tampered = authenticated;
    tampered[10] ^= 1;
    let bad = PhyPayload::from_slice(&tampered).unwrap();
    assert!(!bad.validate_uplink_data_mic(MACVersion::LoRaWAN1_0, 0, 0, 0, &key, &key).unwrap());
}
