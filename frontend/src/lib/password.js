const COMMON = new Set(['password', 'passw0rd', 'p@ssw0rd', 'qwerty', 'qwertyuiop', 'asdfghjkl', 'zxcvbnm',
  'letmein', 'welcome', 'welcome1', 'admin', 'admin123', 'iloveyou', 'monkey', 'dragon', 'football', 'baseball',
  'abc123', '123456', '12345678', '123456789', '1234567890', '111111', '000000', 'changeme', 'healthcare',
  'careconnect', 'doctor', 'patient', 'hospital', 'test', 'secret', 'login', 'master', 'sunshine', 'princess',
  'trustno1', 'hello', 'user', 'helpdesk'])

export function checkPassword(pw, { email = '', name = '' } = {}) {
  const problems = []
  if (pw.length < 10) problems.push('Use at least 10 characters')
  const classes = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((r) => r.test(pw)).length
  if (pw.length < 16 && classes < 3) problems.push('Mix 3 of: lowercase, uppercase, numbers, symbols (or use 16+ characters)')
  const low = pw.toLowerCase()
  if (COMMON.has(low) || COMMON.has(low.replace(/[0-9!@#$%^&*._-]+$/, ''))) problems.push('That password is too common')
  if (new Set(pw).size < 5) problems.push('That password is too repetitive')
  const local = email.split('@')[0].toLowerCase()
  const parts = name.toLowerCase().split(/\W+/).filter((p) => p.length >= 4)
  if ((local.length >= 4 && low.includes(local)) || parts.some((p) => low.includes(p))) {
    problems.push('Do not include your name or email in the password')
  }
  let score = 0
  if (pw.length >= 10) score++
  if (pw.length >= 14) score++
  if (classes >= 3) score++
  if (classes === 4 || pw.length >= 16) score++
  if (problems.length) score = Math.min(score, 1)
  return { problems, score }
}