// High water comes back every 12 hours 25 minutes.
const PERIOD = 12 * 60 + 25;

function nextHighWater(lastMinute, nowMinute) {
  const passed = Math.floor((nowMinute - lastMinute) / PERIOD) + 1;
  return lastMinute + passed * PERIOD;
}

module.exports = { nextHighWater, PERIOD };

if (require.main === module) console.log(nextHighWater(0, 1000));
