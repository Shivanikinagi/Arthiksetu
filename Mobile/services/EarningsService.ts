import { Platform, PermissionsAndroid } from 'react-native';

// Import Native SMS Module safely
let SmsAndroid: any = null;
if (Platform.OS === 'android') {
    try {
        SmsAndroid = require('react-native-get-sms-android').default;
    } catch (e) {
        console.log("SMS Module missing");
    }
}

export const EarningsService = {

    // Calculate Monthly Earnings from SMS
    calculateMonthlyEarnings: async (): Promise<number> => {
        if (Platform.OS !== 'android' || !SmsAndroid) {
            console.log("Earnings Service: Not Android or Module Missing");
            return 0; // Return 0 if not supported (Real behavior)
        }

        try {
            const granted = await PermissionsAndroid.check(PermissionsAndroid.PERMISSIONS.READ_SMS);

            if (!granted) {
                // We won't prompt here to avoid blocking startup. 
                // We assume permissions are requested in Analyzer screen or user grants them.
                return 0;
            }

            return new Promise((resolve, reject) => {
                const filter = {
                    box: 'inbox',
                    maxCount: 200, // Read last 200 messages for better accuracy
                };

                SmsAndroid.list(
                    JSON.stringify(filter),
                    (fail: any) => {
                        console.log("Failed to read SMS", fail);
                        resolve(0);
                    },
                    (count: number, smsList: string) => {
                        const smsArray = JSON.parse(smsList);
                        const total = processSMSForEarnings(smsArray);
                        resolve(total);
                    }
                );
            });

        } catch (err) {
            console.error(err);
            return 0;
        }
    }
};

// ---------------------------------------------------------------------------
// Strict on-device estimate. Mirrors Backend/app/services/sms.py so the
// phone and server agree: only clear credits from a known gig platform with a
// currency-marked amount count. Family transfers, refunds, cashback, OTPs,
// debits and account balances are never counted as income.
// This is a preview only; the ledger of record is /api/v1/ingest/sms.
// ---------------------------------------------------------------------------

const PLATFORM_PATTERNS: RegExp[] = [
    /\bswiggy\b|\bbundl\s+tech/i,
    /\bzomato\b|\beternal\s+(ltd|limited)\b/i,
    /\b(blinkit|grofers)\b|\bblink\s+commerce\b/i,
    /\b(zepto|kiranakart)\b/i,
    /\buber\b/i,
    /\bola\b|\bani\s+technologies\b/i,
    /\b(rapido|roppen)\b/i,
    /\bporter\b|\bsmartshift\b/i,
    /\burban\s*(company|clap)\b/i,
    /\bdunzo\b/i,
    /\bamazon\s+(flex|logistics|transportation)\b/i,
    /\b(flipkart|ekart)\s+(logistics|delivery|payout)\b/i,
];

const AMOUNT = /(?:₹|\bRs\.?|\bINR)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)|([0-9][0-9,]*(?:\.[0-9]{1,2})?)\s*(?:₹|\bRs\b\.?|\bINR\b)/gi;
const NOT_THE_CREDIT = /(bal(ance)?|avl|available|limit|o\/s|outstanding|due)\W{0,3}\s*(is\s*)?:?\s*$/i;
const CREDIT = /\b(credited|deposited|received|added\s+to)\b|\bcr\b/i;
const DEBIT = /\b(debited|withdrawn|spent|deducted|sent\s+to|paid\s+to|purchase)\b|\bdr\b/i;
const OTP = /\b(otp|one[\s-]*time\s+password|verification\s+code)\b/i;
const PROMO = /\b(cashback|offer|win|reward\s+points|coupon|discount)\b/i;

export const parsePlatformCredit = (body: string): number | null => {
    if (!body || OTP.test(body) || PROMO.test(body)) return null;

    const credit = CREDIT.exec(body);
    if (!credit) return null;
    const debit = DEBIT.exec(body);
    if (debit && debit.index < credit.index) return null;

    if (!PLATFORM_PATTERNS.some((p) => p.test(body))) return null;

    AMOUNT.lastIndex = 0;
    let m: RegExpExecArray | null;
    while ((m = AMOUNT.exec(body)) !== null) {
        const before = body.slice(Math.max(0, m.index - 25), m.index);
        if (NOT_THE_CREDIT.test(before)) continue; // skip "Avl Bal Rs 8,430"
        const amount = parseFloat((m[1] || m[2]).replace(/,/g, ''));
        if (!isNaN(amount) && amount > 0) return Math.round(amount * 100) / 100;
    }
    return null;
};

const processSMSForEarnings = (smsArray: any[]): number => {
    const now = new Date();
    let totalPaise = 0; // integer maths avoids float drift

    smsArray.forEach((sms) => {
        const smsDate = new Date(sms.date);
        if (smsDate.getMonth() !== now.getMonth() || smsDate.getFullYear() !== now.getFullYear()) return;
        const amount = parsePlatformCredit(String(sms.body ?? ''));
        if (amount !== null) totalPaise += Math.round(amount * 100);
    });

    return totalPaise / 100;
};
