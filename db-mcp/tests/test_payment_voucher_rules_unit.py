import base64
import unittest

from payment_voucher_rules import MAX_FILE_BYTES, permitted, validate_file
from sales_access import allowed


class VoucherRulesTest(unittest.TestCase):
    def test_permissions(self):
        for user in ({'role':'admin'}, {'role':'operator','sales_job':'sales'},
                     {'role':'operator','sales_job':'manager'}, {'role':'operator','sales_job':'finance'}):
            self.assertTrue(permitted(user))
        for user in (None, {'role':'viewer'}, {'role':'operator','sales_job':'planner'}):
            self.assertFalse(permitted(user))
        for job in ('sales','manager','finance'):
            self.assertTrue(allowed({'sales_job':job},'/api/sales-orders/vouchers','POST'))
            self.assertTrue(allowed({'sales_job':job},'/api/sales-orders/vouchers/file','GET'))
        self.assertFalse(allowed({'sales_job':'planner'},'/api/sales-orders/vouchers','GET'))

    def test_file_types_and_name(self):
        for body, expected in ((b'%PDF-1.7\n', 'application/pdf'),
                               (b'\x89PNG\r\n\x1a\nextra', 'image/png'),
                               (b'\xff\xd8\xffextra', 'image/jpeg')):
            name, kind, decoded = validate_file('folder\\收款凭证', base64.b64encode(body).decode())
            self.assertEqual((name,kind,decoded), ('收款凭证',expected,body))

    def test_invalid_files(self):
        for name, content in (('', 'abc'), ('a\n.pdf','JVBERi0='), ('a.pdf','%%%'),
                              ('a.pdf',base64.b64encode(b'<html>').decode()),
                              ('a.pdf',base64.b64encode(b'%PDF-'+b'a'*MAX_FILE_BYTES).decode())):
            with self.subTest(name=name):
                with self.assertRaises(ValueError): validate_file(name,content)

    def test_file_at_size_limit_is_accepted(self):
        body=b'%PDF-'+b'a'*(MAX_FILE_BYTES-5)
        self.assertEqual(len(validate_file('a.pdf',base64.b64encode(body).decode())[2]),MAX_FILE_BYTES)


if __name__ == '__main__':
    unittest.main()
