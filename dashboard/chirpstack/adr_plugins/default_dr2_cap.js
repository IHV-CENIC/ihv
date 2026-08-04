// ChirpStack v4.19 default ADR behavior with a surgical US915 DR2 ceiling.
// Keep this aligned with examples/adr_plugins/default.js in ChirpStack.
// Re-audit the complete algorithm against upstream on every ChirpStack upgrade.

const MAX_DR = 2;
const REQUIRED_HISTORY_COUNT = 20;

export function name() {
  return "Default ADR with DR2 ceiling";
}

export function id() {
  return "default_dr2_cap";
}

export function handle(req) {
  const response = {
    dr: req.dr,
    txPowerIndex: req.txPowerIndex,
    nbTrans: req.nbTrans,
  };
  if (!req.adr) {
    return response;
  }

  const maxDr = Math.min(req.maxDr, MAX_DR);
  if (req.dr > maxDr) {
    response.dr = maxDr;
  }
  response.nbTrans = getNbTrans(req.nbTrans, getPacketLossPercentage(req));

  const snrMargin = getMaxSnr(req) - req.requiredSnrForDr - req.installationMargin;
  const stepCount = Math.trunc(snrMargin / 3);
  if (stepCount < 0 && getHistoryCount(req) !== REQUIRED_HISTORY_COUNT) {
    return response;
  }

  [response.txPowerIndex, response.dr] = getIdealSettings(
    stepCount,
    response.txPowerIndex,
    response.dr,
    req.maxTxPowerIndex,
    maxDr,
  );
  return response;
}

function getIdealSettings(stepCount, txPowerIndex, dr, maxTxPowerIndex, maxDr) {
  while (stepCount !== 0) {
    if (stepCount > 0) {
      if (dr < maxDr) {
        dr += 1;
      } else if (txPowerIndex < maxTxPowerIndex) {
        txPowerIndex += 1;
      }
      stepCount -= 1;
    } else {
      txPowerIndex = Math.max(txPowerIndex - 1, 0);
      stepCount += 1;
    }
  }
  return [txPowerIndex, dr];
}

function getHistoryCount(req) {
  return req.uplinkHistory.filter((item) => item.txPowerIndex === req.txPowerIndex).length;
}

function getMaxSnr(req) {
  return req.uplinkHistory.reduce((maximum, item) => Math.max(maximum, item.maxSnr), -999);
}

function getNbTrans(currentNbTrans, packetLossRate) {
  const packetLossTable = [
    [1, 1, 2],
    [1, 2, 3],
    [2, 3, 3],
    [3, 3, 3],
  ];
  const index = Math.min(Math.max(currentNbTrans, 1), 3) - 1;
  if (packetLossRate < 5) {
    return packetLossTable[0][index];
  }
  if (packetLossRate < 10) {
    return packetLossTable[1][index];
  }
  if (packetLossRate < 30) {
    return packetLossTable[2][index];
  }
  return packetLossTable[3][index];
}

function getPacketLossPercentage(req) {
  if (req.uplinkHistory.length < REQUIRED_HISTORY_COUNT) {
    return 0;
  }
  let lostPackets = 0;
  let previousFCnt = req.uplinkHistory[0].fCnt;
  for (const item of req.uplinkHistory.slice(1)) {
    lostPackets += item.fCnt - previousFCnt - 1;
    previousFCnt = item.fCnt;
  }
  return (lostPackets / req.uplinkHistory.length) * 100;
}
