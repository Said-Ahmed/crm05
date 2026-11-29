// Money stays integer cents even above Number.MAX_SAFE_INTEGER. Only the bounded
// ratio (0..10000) is converted to Number for CSS geometry, never the amount.
export const cents = value => BigInt(value.replace('.', ''))
export function barWidth(value, maximum) {
  return maximum === 0n ? 0 : Number(cents(value) * 10000n / maximum) / 100
}
