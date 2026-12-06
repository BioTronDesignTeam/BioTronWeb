// Match the admin API's Discord snowflake validation.
export function isDiscordId(value: string): boolean {
  return /^\d{15,25}$/.test(value);
}
