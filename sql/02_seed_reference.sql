-- Reference data: USPS state codes, ANSI/FIPS state codes, US Census regions.
-- Idempotent: re-running updates names/regions in place and never duplicates rows.
INSERT INTO state (state_code, state_fips, state_name, census_region) VALUES
 ('AL','01','Alabama','South'),            ('AK','02','Alaska','West'),
 ('AZ','04','Arizona','West'),             ('AR','05','Arkansas','South'),
 ('CA','06','California','West'),          ('CO','08','Colorado','West'),
 ('CT','09','Connecticut','Northeast'),    ('DE','10','Delaware','South'),
 ('DC','11','District of Columbia','South'),('FL','12','Florida','South'),
 ('GA','13','Georgia','South'),            ('HI','15','Hawaii','West'),
 ('ID','16','Idaho','West'),               ('IL','17','Illinois','Midwest'),
 ('IN','18','Indiana','Midwest'),          ('IA','19','Iowa','Midwest'),
 ('KS','20','Kansas','Midwest'),           ('KY','21','Kentucky','South'),
 ('LA','22','Louisiana','South'),          ('ME','23','Maine','Northeast'),
 ('MD','24','Maryland','South'),           ('MA','25','Massachusetts','Northeast'),
 ('MI','26','Michigan','Midwest'),         ('MN','27','Minnesota','Midwest'),
 ('MS','28','Mississippi','South'),        ('MO','29','Missouri','Midwest'),
 ('MT','30','Montana','West'),             ('NE','31','Nebraska','Midwest'),
 ('NV','32','Nevada','West'),              ('NH','33','New Hampshire','Northeast'),
 ('NJ','34','New Jersey','Northeast'),     ('NM','35','New Mexico','West'),
 ('NY','36','New York','Northeast'),       ('NC','37','North Carolina','South'),
 ('ND','38','North Dakota','Midwest'),     ('OH','39','Ohio','Midwest'),
 ('OK','40','Oklahoma','South'),           ('OR','41','Oregon','West'),
 ('PA','42','Pennsylvania','Northeast'),   ('RI','44','Rhode Island','Northeast'),
 ('SC','45','South Carolina','South'),     ('SD','46','South Dakota','Midwest'),
 ('TN','47','Tennessee','South'),          ('TX','48','Texas','South'),
 ('UT','49','Utah','West'),                ('VT','50','Vermont','Northeast'),
 ('VA','51','Virginia','South'),           ('WA','53','Washington','West'),
 ('WV','54','West Virginia','South'),      ('WI','55','Wisconsin','Midwest'),
 ('WY','56','Wyoming','West'),
 ('AS','60','American Samoa','Territory'), ('GU','66','Guam','Territory'),
 ('MP','69','Northern Mariana Islands','Territory'),
 ('PR','72','Puerto Rico','Territory'),    ('VI','78','U.S. Virgin Islands','Territory')
AS new
ON DUPLICATE KEY UPDATE
    state_fips    = new.state_fips,
    state_name    = new.state_name,
    census_region = new.census_region;
