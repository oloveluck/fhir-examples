#!/usr/bin/env python3
"""Make the 75 clinic-record tasks under tasks/NN/.

For every patient the answer is chosen first; records are then written that
give that answer.  Patients chosen to carry a kind of mess get records in
which that mess decides the answer (a careless reading of that kind gives a
different answer).  Deterministic: every task uses its own fixed seed.
"""
import copy
import json
import math
import os
import random
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
LOCAL = timezone(timedelta(hours=-7))          # Arizona time, no DST
UTC = timezone.utc

LOINC = 'http://loinc.org'
UCUM = 'http://unitsofmeasure.org'
SCT = 'http://snomed.info/sct'
RXN = 'http://www.nlm.nih.gov/research/umls/rxnorm'
ICD = 'http://hl7.org/fhir/sid/icd-10-cm'
LOCAL_OBS = 'http://clinic.example.org/fhir/CodeSystem/local-observation'
LOCAL_RX = 'http://clinic.example.org/fhir/CodeSystem/formulary'
OBS_CAT = 'http://terminology.hl7.org/CodeSystem/observation-category'

# --------------------------------------------------------------------------
# Measurements
# --------------------------------------------------------------------------


def lin(f):
    return dict(to_c=lambda a, f=f: a * f, to_a=lambda c, f=f: c / f)


def div(f):
    return dict(to_c=lambda a, f=f: a / f, to_a=lambda c, f=f: c * f)


M = {
    'hba1c': dict(name='HbA1c', noun='result', cat='laboratory',
                  p=('4548-4', 'Hemoglobin A1c/Hemoglobin.total in Blood'),
                  alt=[('17856-6', 'Hemoglobin A1c/Hemoglobin.total in Blood by HPLC'),
                       ('4549-2', 'Hemoglobin A1c/Hemoglobin.total in Blood by Electrophoresis')],
                  local=('HBA1C', 'Glycated haemoglobin'),
                  u=('%', '%'), dec=1, lo=5.4, hi=12.8, gap=0.3,
                  au=('mmol/mol', 'mmol/mol'), adec=0,
                  to_c=lambda a: 0.09148 * a + 2.152, to_a=lambda c: (c - 2.152) / 0.09148),
    'glucose': dict(name='fasting glucose', noun='result', cat='laboratory',
                    p=('1558-6', 'Fasting glucose [Mass/volume] in Serum or Plasma'),
                    alt=[('14771-0', 'Fasting glucose [Moles/volume] in Serum or Plasma')],
                    local=('GLUF', 'Glucose fasting'),
                    u=('mg/dL', 'mg/dL'), dec=0, lo=52, hi=260, gap=7,
                    au=('mmol/L', 'mmol/L'), adec=1, **lin(18.0)),
    'creat': dict(name='serum creatinine', noun='result', cat='laboratory',
                  p=('2160-0', 'Creatinine [Mass/volume] in Serum or Plasma'),
                  alt=[('38483-4', 'Creatinine [Mass/volume] in Blood')],
                  local=('CREA', 'Creatinine'),
                  u=('mg/dL', 'mg/dL'), dec=2, lo=0.6, hi=3.2, gap=0.12,
                  au=('umol/L', 'µmol/L'), adec=0, **div(88.4)),
    'egfr': dict(name='eGFR', noun='result', cat='laboratory',
                 p=('62238-1', 'Glomerular filtration rate/1.73 sq M.predicted [Volume Rate/Area] in Serum, Plasma or Blood by Creatinine-based formula (CKD-EPI)'),
                 alt=[('98979-8', 'Glomerular filtration rate/1.73 sq M.predicted [Volume Rate/Area] in Serum, Plasma or Blood by Creatinine-based formula (CKD-EPI 2021)'),
                      ('33914-3', 'Glomerular filtration rate/1.73 sq M.predicted [Volume Rate/Area] in Serum or Plasma by Creatinine-based formula (MDRD)')],
                 local=('EGFR', 'eGFR'),
                 u=('mL/min/{1.73_m2}', 'mL/min/1.73m2'), dec=0, lo=16, hi=112, gap=5),
    'uacr': dict(name='urine albumin/creatinine ratio', noun='result', cat='laboratory',
                 p=('9318-7', 'Albumin/Creatinine [Mass Ratio] in Urine'),
                 alt=[('14959-1', 'Microalbumin/Creatinine [Mass Ratio] in Urine')],
                 local=('UACR', 'Urine albumin creatinine ratio'),
                 u=('mg/g', 'mg/g'), dec=0, lo=4, hi=650, gap=8, log=True,
                 au=('mg/mmol', 'mg/mmol'), adec=1, **lin(8.84)),
    'ldl': dict(name='LDL cholesterol', noun='result', cat='laboratory',
                p=('13457-7', 'Cholesterol in LDL [Mass/volume] in Serum or Plasma by calculation'),
                alt=[('18262-6', 'Cholesterol in LDL [Mass/volume] in Serum or Plasma by Direct assay'),
                     ('2089-1', 'Cholesterol in LDL [Mass/volume] in Serum or Plasma')],
                local=('LDLC', 'LDL cholesterol'),
                u=('mg/dL', 'mg/dL'), dec=0, lo=42, hi=212, gap=8,
                au=('mmol/L', 'mmol/L'), adec=2, **lin(38.67)),
    'chol': dict(name='total cholesterol', noun='result', cat='laboratory',
                 p=('2093-3', 'Cholesterol [Mass/volume] in Serum or Plasma'),
                 alt=[('14647-2', 'Cholesterol [Moles/volume] in Serum or Plasma')],
                 local=('CHOL', 'Cholesterol total'),
                 u=('mg/dL', 'mg/dL'), dec=0, lo=128, hi=305, gap=10,
                 au=('mmol/L', 'mmol/L'), adec=2, **lin(38.67)),
    'hdl': dict(name='HDL cholesterol', noun='result', cat='laboratory',
                p=('2085-9', 'Cholesterol in HDL [Mass/volume] in Serum or Plasma'),
                alt=[('14646-4', 'Cholesterol in HDL [Moles/volume] in Serum or Plasma')],
                local=('HDLC', 'HDL cholesterol'),
                u=('mg/dL', 'mg/dL'), dec=0, lo=24, hi=86, gap=4,
                au=('mmol/L', 'mmol/L'), adec=2, **lin(38.67)),
    'trig': dict(name='triglycerides', noun='result', cat='laboratory',
                 p=('2571-8', 'Triglyceride [Mass/volume] in Serum or Plasma'),
                 alt=[('14927-8', 'Triglyceride [Moles/volume] in Serum or Plasma')],
                 local=('TRIG', 'Triglycerides'),
                 u=('mg/dL', 'mg/dL'), dec=0, lo=58, hi=460, gap=15,
                 au=('mmol/L', 'mmol/L'), adec=2, **lin(88.57)),
    'k': dict(name='potassium', noun='result', cat='laboratory',
              p=('2823-3', 'Potassium [Moles/volume] in Serum or Plasma'),
              alt=[('6298-4', 'Potassium [Moles/volume] in Blood')],
              local=('K', 'Potassium'),
              u=('mmol/L', 'mmol/L'), dec=1, lo=3.3, hi=6.3, gap=0.3),
    'hgb': dict(name='haemoglobin', noun='result', cat='laboratory',
                p=('718-7', 'Hemoglobin [Mass/volume] in Blood'),
                alt=[('20509-6', 'Hemoglobin [Mass/volume] in Blood by calculation')],
                local=('HGB', 'Haemoglobin'),
                u=('g/dL', 'g/dL'), dec=1, lo=8.8, hi=16.6, gap=0.5,
                au=('g/L', 'g/L'), adec=0, **div(10.0)),
    'weight': dict(name='weight', noun='measurement', cat='vital-signs',
                   p=('29463-7', 'Body weight'),
                   alt=[('3141-9', 'Body weight Measured')],
                   local=('WT', 'Weight'),
                   u=('kg', 'kg'), dec=1, lo=52, hi=142, gap=3,
                   au=('[lb_av]', 'lb'), adec=1, **lin(0.45359237)),
    'bmi': dict(name='BMI', noun='measurement', cat='vital-signs',
                p=('39156-5', 'Body mass index (BMI) [Ratio]'), alt=[],
                local=('BMI', 'Body mass index'),
                u=('kg/m2', 'kg/m2'), dec=1, lo=19, hi=46, gap=1),
    'hr': dict(name='heart rate', noun='measurement', cat='vital-signs',
               p=('8867-4', 'Heart rate'), alt=[],
               local=('HR', 'Pulse'),
               u=('/min', 'beats/minute'), dec=0, lo=52, hi=112, gap=4),
    'bp': dict(name='blood pressure reading', noun='', cat='vital-signs', bp=True,
               p=('85354-9', 'Blood pressure panel with all children optional'),
               alt=[('55284-4', 'Blood pressure systolic and diastolic')],
               local=('BP', 'Blood pressure'),
               u=('mm[Hg]', 'mmHg'), dec=0, slo=104, shi=188, dlo=58, dhi=112, gap=6),
}
UNIT_WORDS = {'%': '%', 'mg/dL': 'mg/dL', 'mmol/L': 'mmol/L', 'mL/min/{1.73_m2}': 'mL/min/1.73 m²',
              'mg/g': 'mg/g', 'g/dL': 'g/dL', 'kg': 'kg', 'kg/m2': 'kg/m²',
              '/min': 'beats per minute', 'mm[Hg]': 'mm Hg'}

DRUGS = {
    'metformin': dict(name='metformin', p=('861007', 'metformin hydrochloride 500 MG Oral Tablet'),
                      alt=[('860975', '24 HR metformin hydrochloride 500 MG Extended Release Oral Tablet'),
                           ('6809', 'metformin')],
                      local=('MET500', 'Metformin 500 mg tablet'), sig='500 mg by mouth twice daily with meals'),
    'amlodipine': dict(name='amlodipine', p=('197361', 'amlodipine 5 MG Oral Tablet'),
                       alt=[('308135', 'amlodipine 10 MG Oral Tablet'), ('17767', 'amlodipine')],
                       local=('AML5', 'Amlodipine 5 mg tablet'), sig='5 mg by mouth once daily'),
    'atorvastatin': dict(name='atorvastatin', p=('617310', 'atorvastatin 20 MG Oral Tablet'),
                         alt=[('259255', 'atorvastatin 80 MG Oral Tablet'), ('83367', 'atorvastatin')],
                         local=('ATV20', 'Atorvastatin 20 mg tablet'), sig='20 mg by mouth at night'),
    'hctz': dict(name='hydrochlorothiazide', p=('310798', 'hydrochlorothiazide 25 MG Oral Tablet'),
                 alt=[('5487', 'hydrochlorothiazide')],
                 local=('HCTZ25', 'Hydrochlorothiazide 25 mg tablet'), sig='25 mg by mouth every morning'),
    'lisinopril': dict(name='lisinopril', p=('314076', 'lisinopril 10 MG Oral Tablet'),
                       alt=[('314077', 'lisinopril 20 MG Oral Tablet'), ('29046', 'lisinopril')],
                       local=('LIS10', 'Lisinopril 10 mg tablet'), sig='10 mg by mouth once daily'),
}

CONDS = {
    'htn': dict(name='hypertension', p=(SCT, '38341003', 'Hypertensive disorder, systemic arterial (disorder)'),
                alt=[(SCT, '59621000', 'Essential hypertension (disorder)'),
                     (ICD, 'I10', 'Essential (primary) hypertension')]),
    'ckd': dict(name='chronic kidney disease (any stage)', p=(SCT, '709044004', 'Chronic kidney disease (disorder)'),
                alt=[(SCT, '433144002', 'Chronic kidney disease stage 3 (disorder)'),
                     (SCT, '431857002', 'Chronic kidney disease stage 4 (disorder)'),
                     (ICD, 'N18.30', 'Chronic kidney disease, stage 3 unspecified'),
                     (ICD, 'N18.4', 'Chronic kidney disease, stage 4 (severe)'),
                     (ICD, 'N18.9', 'Chronic kidney disease, unspecified')]),
    't2d': dict(name='type 2 diabetes', p=(SCT, '44054006', 'Diabetes mellitus type 2 (disorder)'),
                alt=[(ICD, 'E11.9', 'Type 2 diabetes mellitus without complications'),
                     (ICD, 'E11.65', 'Type 2 diabetes mellitus with hyperglycemia')]),
}
OTHER_CONDS = [(SCT, '55822004', 'Hyperlipidemia (disorder)'),
               (SCT, '414916001', 'Obesity (disorder)'),
               (SCT, '46635009', 'Diabetes mellitus type 1 (disorder)'),
               (SCT, '714628002', 'Prediabetes (finding)'),
               (SCT, '38341003', 'Hypertensive disorder, systemic arterial (disorder)'),
               (SCT, '44054006', 'Diabetes mellitus type 2 (disorder)'),
               (SCT, '709044004', 'Chronic kidney disease (disorder)')]

# --------------------------------------------------------------------------
# The 75 tasks: (question type, subject, parameters, kinds of mess)
# Five blocks of fifteen with the same pattern of kinds and mess, so any
# fifteen tasks in a row hold every kind of question and of mess.
# --------------------------------------------------------------------------
SPECS = [
    # block A
    ('latest_cmp', 'hba1c', dict(asof='2025-06-30', op='ge', thr=8.0), [2, 5]),
    ('latest_value', 'egfr', dict(asof='2025-03-31'), [1]),
    ('count', 'hba1c', dict(win=('2024-01-01', '2024-12-31')), [3, 4]),
    ('any_cmp', 'bp', dict(win=('2025-01-01', '2025-06-30'), op='ge', thr=160, ext='sys'), []),
    ('latest_value', 'ldl', dict(asof='2025-09-30'), [2, 3, 4]),
    ('count_cmp', 'glucose', dict(win=('2024-07-01', '2025-06-30'), op='ge', thr=126), [1, 2]),
    ('meds_any', 'metformin', dict(win=('2025-01-01', '2025-06-30')), [3, 4]),
    ('latest_value', 'weight', dict(asof='2025-05-31'), [5]),
    ('meds_count', 'amlodipine', dict(win=('2024-01-01', '2024-12-31')), []),
    ('any', 'uacr', dict(win=('2024-01-01', '2024-12-31')), [1, 4]),
    ('latest_value', 'creat', dict(asof='2025-04-30'), [2, 5]),
    ('days', 'bp', dict(win=('2025-02-01', '2025-04-30')), [1, 5]),
    ('latest_cmp', 'chol', dict(asof='2024-12-31', op='ge', thr=240), [2, 3]),
    ('latest_value', 'bp', dict(win=('2025-04-01', '2025-06-30'), ext='sys'), [1, 4, 5]),
    ('count_cmp', 'ldl', dict(win=('2024-01-01', '2024-12-31'), op='ge', thr=100), [2, 3, 4]),
    # block B
    ('latest_cmp', 'ldl', dict(asof='2025-03-31', op='lt', thr=70), [2, 5]),
    ('latest_value', 'bmi', dict(asof='2025-08-31'), [1]),
    ('count', 'uacr', dict(win=('2023-07-01', '2025-06-30')), [3, 4]),
    ('any_cmp', 'k', dict(win=('2024-01-01', '2024-12-31'), op='ge', thr=5.5), []),
    ('latest_value', 'hba1c', dict(asof='2025-02-28'), [2, 3, 4]),
    ('count_cmp', 'creat', dict(win=('2024-01-01', '2025-06-30'), op='gt', thr=1.5), [1, 2]),
    ('cond_has', 'htn', dict(asof='2025-01-01'), [3, 4]),
    ('latest_value', 'k', dict(win=('2025-01-01', '2025-06-30')), [5]),
    ('visits_count', None, dict(win=('2025-01-01', '2025-06-30')), [3, 5]),
    ('any', 'hba1c', dict(win=('2025-01-01', '2025-06-30')), [1, 4]),
    ('latest_value', 'trig', dict(asof='2025-06-30'), [2, 5]),
    ('days', 'weight', dict(win=('2025-01-01', '2025-06-30')), [1, 5]),
    ('latest_cmp', 'hba1c', dict(asof='2024-12-31', op='lt', thr=7.0), [2, 3]),
    ('latest_value', 'bp', dict(asof='2025-03-31', ext='dia'), [1, 4, 5]),
    ('count_cmp', 'hba1c', dict(win=('2023-01-01', '2024-12-31'), op='ge', thr=9.0), [2, 3, 4]),
    # block C
    ('latest_cmp', 'uacr', dict(asof='2025-06-30', op='ge', thr=30), [2, 5]),
    ('latest_value', 'hba1c', dict(win=('2025-01-01', '2025-06-30')), [1]),
    ('count', 'bp', dict(win=('2025-01-01', '2025-03-31')), [3, 4]),
    ('latest_cmp', 'egfr', dict(asof='2025-06-30', op='lt', thr=60), []),
    ('latest_value', 'uacr', dict(asof='2025-03-31'), [2, 3, 4]),
    ('count_cmp', 'trig', dict(win=('2024-01-01', '2025-06-30'), op='ge', thr=200), [1, 2]),
    ('meds_any', 'atorvastatin', dict(win=('2024-01-01', '2024-12-31')), [3, 4]),
    ('latest_value', 'hdl', dict(asof='2025-06-30'), [5]),
    ('visits_count', None, dict(win=('2024-07-01', '2024-12-31')), []),
    ('any', 'ldl', dict(win=('2024-01-01', '2024-12-31')), [1, 4]),
    ('latest_value', 'hgb', dict(asof='2025-05-31'), [2, 5]),
    ('days', 'glucose', dict(win=('2025-01-01', '2025-06-30')), [1, 5]),
    ('latest_cmp', 'creat', dict(asof='2025-06-30', op='ge', thr=1.5), [2, 3]),
    ('latest_value', 'ldl', dict(win=('2025-01-01', '2025-06-30')), [1, 4, 5]),
    ('count_cmp', 'chol', dict(win=('2024-01-01', '2024-12-31'), op='ge', thr=200), [2, 3, 4]),
    # block D
    ('latest_cmp', 'hgb', dict(asof='2025-03-31', op='lt', thr=12.0), [2, 5]),
    ('latest_value', 'uacr', dict(win=('2024-01-01', '2024-12-31')), [1]),
    ('count', 'egfr', dict(win=('2024-01-01', '2025-06-30')), [3, 4]),
    ('meds_any', 'hctz', dict(win=('2024-07-01', '2025-06-30')), []),
    ('latest_value', 'chol', dict(asof='2024-12-31'), [2, 3, 4]),
    ('count_cmp', 'uacr', dict(win=('2023-01-01', '2025-06-30'), op='ge', thr=30), [1, 2]),
    ('cond_has', 'ckd', dict(asof='2025-06-30'), [3, 4]),
    ('latest_value', 'egfr', dict(win=('2025-01-01', '2025-06-30')), [5]),
    ('meds_count', 'metformin', dict(win=('2024-01-01', '2025-06-30')), [3, 5]),
    ('any', 'creat', dict(win=('2025-01-01', '2025-06-30')), [1, 4]),
    ('latest_value', 'weight', dict(asof='2025-09-30'), [2, 5]),
    ('days', 'k', dict(win=('2024-07-01', '2025-06-30')), [1, 5]),
    ('latest_cmp', 'glucose', dict(asof='2025-06-30', op='ge', thr=130), [2, 3]),
    ('latest_value', 'bp', dict(asof='2024-12-31', ext='sys'), [1, 4, 5]),
    ('count_cmp', 'glucose', dict(win=('2024-01-01', '2025-06-30'), op='lt', thr=70), [2, 3, 4]),
    # block E
    ('latest_cmp', 'trig', dict(asof='2025-06-30', op='ge', thr=150), [2, 5]),
    ('latest_value', 'weight', dict(win=('2025-01-01', '2025-03-31')), [1]),
    ('count', 'weight', dict(win=('2025-01-01', '2025-06-30')), [3, 4]),
    ('visits_any', None, dict(win=('2025-01-01', '2025-03-31')), []),
    ('latest_value', 'creat', dict(asof='2024-12-31'), [2, 3, 4]),
    ('count_cmp', 'hdl', dict(win=('2023-07-01', '2025-06-30'), op='lt', thr=40), [1, 2]),
    ('cond_has', 't2d', dict(asof='2024-12-31'), [3, 4]),
    ('latest_value', 'hr', dict(asof='2025-06-30'), [5]),
    ('meds_count', 'lisinopril', dict(win=('2024-07-01', '2025-06-30')), []),
    ('any', 'k', dict(win=('2025-01-01', '2025-06-30')), [1, 4]),
    ('latest_value', 'hba1c', dict(asof='2025-09-30'), [2, 5]),
    ('days', 'creat', dict(win=('2024-01-01', '2025-06-30')), [1, 5]),
    ('latest_cmp', 'weight', dict(asof='2025-06-30', op='ge', thr=100), [2, 3]),
    ('latest_value', 'glucose', dict(asof='2025-09-30'), [1, 4, 5]),
    ('count_cmp', 'hgb', dict(win=('2024-01-01', '2025-06-30'), op='lt', thr=12.0), [2, 3, 4]),
]

KIND = {'latest_value': 'quantity', 'latest_cmp': 'boolean', 'any_cmp': 'boolean', 'any': 'boolean',
        'count': 'count', 'count_cmp': 'count', 'days': 'count', 'visits_count': 'count',
        'visits_any': 'boolean', 'meds_count': 'count', 'meds_any': 'boolean', 'cond_has': 'boolean'}
BASE = {'visits_count': 'count', 'visits_any': 'any', 'meds_count': 'count', 'meds_any': 'any',
        'cond_has': 'any'}
RES = {'visits_count': 'enc', 'visits_any': 'enc', 'meds_count': 'med', 'meds_any': 'med',
       'cond_has': 'cond'}

AMBIG = object()
CARELESS = {1: ['1a', '1b'], 2: ['2a', '2b'], 3: ['3'], 4: ['4'], 5: ['5a', '5b']}


class Task:
    def __init__(self, idx, spec):
        typ, key, par, mess = spec
        self.idx, self.typ, self.key, self.mess = idx, typ, key, sorted(mess)
        self.kind = KIND[typ]
        self.base = BASE.get(typ, typ)
        self.res = RES.get(typ, 'obs')
        self.M = M[key] if self.res == 'obs' else None
        self.drug = DRUGS[key] if self.res == 'med' else None
        self.cond = CONDS[key] if self.res == 'cond' else None
        if 'win' in par:
            self.start, self.end = date.fromisoformat(par['win'][0]), date.fromisoformat(par['win'][1])
        else:
            self.start, self.end = None, date.fromisoformat(par['asof'])
        self.op, self.thr, self.ext = par.get('op'), par.get('thr'), par.get('ext')
        if self.res == 'cond':
            self.lo = self.end - timedelta(days=1500)
        else:
            self.lo = self.start or (self.end - timedelta(days=700))
        self.dec = self.M['dec'] if self.M else 0
        self.tol = 0.5 * 10 ** (-self.dec) if self.kind == 'quantity' else 0

    # value helpers --------------------------------------------------------
    def x(self, v):
        """The number a threshold or a quantity answer looks at."""
        if self.M.get('bp'):
            return v[1] if self.ext == 'dia' else v[0]
        return v

    def pred(self, v):
        x = self.x(v)
        return {'ge': x >= self.thr, 'gt': x > self.thr, 'lt': x < self.thr}[self.op]

    def in_range(self, d):
        return (self.start is None or d >= self.start) and d <= self.end


# --------------------------------------------------------------------------
# Abstract events and their reading
# --------------------------------------------------------------------------

def wall(t):
    """Read a time's wall clock as if it were Arizona time."""
    return t.replace(tzinfo=LOCAL)


def evaluate(T, evs, mode=None):
    """The answer the events give under the conventions (mode None) or under
    one careless reading (mode '1a' .. '5b')."""
    items = []
    for e in evs:
        if e['st'] != 'ok' and mode != '3':
            continue
        if mode == '4' and e['code'] != 'p':
            continue
        t = e['t']
        if e['pend'] is not None:
            if mode == '1a':
                continue
            if mode == '1b':
                t = e['pend']
        if mode == '5a' and e['wr'] == 'Z':
            t = wall(t.astimezone(UTC))
        if mode == '5b':
            t = wall(t.astimezone(UTC))
        v = e['v']
        if e['unit'] == 'a':
            if mode == '2a':
                continue
            v = e['raw'] if mode == '2b' else T.M['to_c'](e['raw'])
        if T.in_range(t.date()):
            items.append((t, v))
    b = T.base
    if b in ('latest_value', 'latest_cmp'):
        if not items:
            return None if b == 'latest_value' else False
        items.sort(key=lambda it: it[0])
        if len(items) > 1 and items[-1][0] == items[-2][0]:
            return AMBIG
        v = items[-1][1]
        return T.x(v) if b == 'latest_value' else T.pred(v)
    if b == 'any_cmp':
        return any(T.pred(v) for _, v in items)
    if b == 'any':
        return bool(items)
    if b == 'count':
        return len(items)
    if b == 'count_cmp':
        return sum(1 for _, v in items if T.pred(v))
    if b == 'days':
        return len({t.date() for t, _ in items})
    raise ValueError(b)


def same(T, a, b, strict):
    if a is AMBIG or b is AMBIG:
        return False
    if T.kind == 'quantity':
        if a is None or b is None:
            return a is None and b is None
        return abs(a - b) <= (0.6 if strict else 1.0) * T.tol
    return a == b


def flips(T, evs, k, ans):
    for mode in CARELESS[k]:
        r = evaluate(T, evs, mode)
        if r is not AMBIG and not same(T, r, ans, False):
            return True
    return False


def no_ties(evs):
    ts = [e['t'] for e in evs if e['st'] == 'ok']
    return len(ts) == len(set(ts))


# --------------------------------------------------------------------------
# Building events
# --------------------------------------------------------------------------

class B:
    def __init__(self, T, rnd):
        self.T, self.r = T, rnd

    def day(self, a, b):
        return a + timedelta(days=self.r.randint(0, (b - a).days))

    def days(self, a, b, n):
        pool = (b - a).days + 1
        return sorted(a + timedelta(days=i) for i in self.r.sample(range(pool), n))

    def safe(self, d, avoid_hour=None):
        """A time of day that every reading puts on the same date."""
        while True:
            h = self.r.randint(8, 15 if self.T.res == 'enc' else 16)
            if h != avoid_hour:
                break
        return datetime(d.year, d.month, d.day, h, self.r.randint(0, 59), tzinfo=LOCAL)

    def late(self, d):
        """Late evening: the UTC date is already the next day."""
        m = self.r.randint(17 * 60 + 30, 23 * 60 + 45)
        return datetime(d.year, d.month, d.day, m // 60, m % 60, tzinfo=LOCAL)

    def val(self, side=None):
        T, m, r = self.T, self.T.M, self.r
        if m is None:
            return None
        for _ in range(10000):
            if m.get('bp'):
                s = r.randint(m['slo'], m['shi'])
                v = (s, r.randint(max(m['dlo'], s - 80), min(m['dhi'], s - 25)))
            elif m.get('log'):
                v = round(math.exp(r.uniform(math.log(m['lo']), math.log(m['hi']))), m['dec'])
            else:
                v = round(r.uniform(m['lo'], m['hi']), m['dec'])
            if m['dec'] == 0 and not m.get('bp'):
                v = int(v)
            if T.thr is not None:
                if abs(T.x(v) - T.thr) < m['gap']:
                    continue
                if side is not None and T.pred(v) != side:
                    continue
            return v
        raise RuntimeError('no value')

    def val_for(self, ans):
        """A value whose reading is exactly the quantity answer."""
        m, r = self.T.M, self.r
        if m.get('bp'):
            if self.T.ext == 'sys':
                return (ans, r.randint(max(m['dlo'], ans - 80), min(m['dhi'], ans - 25)))
            return (r.randint(max(m['slo'], ans + 25), min(m['shi'], ans + 80)), ans)
        return ans

    def answer_value(self):
        return self.T.x(self.val())

    def ev(self, t, v=None):
        T = self.T
        e = dict(t=t, pend=None, v=v, code='p', altcode=0, unit='c', raw=None, st='ok',
                 wr=self.r.choice('LZ'), sub=None)
        if T.res == 'med':
            e['sub'] = self.r.choice(['active', 'active', 'completed', 'stopped'])
        if T.res == 'enc':
            e['sub'] = self.r.random() < 0.25          # telephone visit
        return e

    def outs(self, n_after=(0, 2), n_before=(0, 2)):
        T, r, out = self.T, self.r, []
        horizon = 200 if T.res == 'cond' else 150
        for _ in range(r.randint(*n_after)):
            out.append(self.ev(self.safe(T.end + timedelta(days=r.randint(1, horizon))), self.val()))
        if T.start is not None:
            for _ in range(r.randint(*n_before)):
                out.append(self.ev(self.safe(T.start - timedelta(days=r.randint(1, 300))), self.val()))
        return out

    def inside(self, vals):
        ds = self.days(self.T.lo, self.T.end, len(vals))
        return [self.ev(self.safe(d), v) for d, v in zip(ds, vals)]

    def plain(self, ans):
        T, r, b = self.T, self.r, self.T.base
        if b == 'latest_value':
            if ans is None:
                return self.outs()
            n = r.randint(1, 4)
            return self.inside([self.val() for _ in range(n - 1)] + [self.val_for(ans)]) + self.outs()
        if b == 'latest_cmp':
            if not ans and r.random() < 0.2:
                return self.outs()
            n = r.randint(1, 4)
            return self.inside([self.val() for _ in range(n - 1)] + [self.val(ans)]) + self.outs()
        if b == 'any_cmp':
            if ans:
                n = r.randint(1, 4)
                vals = [self.val() for _ in range(n)]
                vals[r.randrange(n)] = self.val(True)
            else:
                vals = [self.val(False) for _ in range(r.randint(0, 4))]
            return self.inside(vals) + self.outs()
        if b == 'any':
            return self.inside([self.val() for _ in range(r.randint(1, 3) if ans else 0)]) + self.outs()
        if b == 'count':
            return self.inside([self.val() for _ in range(ans)]) + self.outs()
        if b == 'count_cmp':
            vals = [self.val(True) for _ in range(ans)] + [self.val(False) for _ in range(r.randint(0, 3))]
            r.shuffle(vals)
            return self.inside(vals) + self.outs()
        if b == 'days':
            evs = []
            for d in self.days(T.lo, T.end, ans):
                first = self.ev(self.safe(d), self.val())
                evs.append(first)
                if r.random() < 0.2:
                    evs.append(self.ev(self.safe(d, avoid_hour=first['t'].hour), self.val()))
            return evs + self.outs()
        raise ValueError(b)

    # mutations: each adds or changes records with one kind of mess only ----
    def latest_in(self, evs):
        c = [e for e in evs if e['st'] == 'ok' and self.T.in_range(e['t'].date())]
        return max(c, key=lambda e: e['t']) if c else None

    def mutate(self, k, evs):
        T, r = self.T, self.r
        evs = copy.deepcopy(evs)
        valid = [e for e in evs if e['st'] == 'ok']
        inr = [e for e in valid if T.in_range(e['t'].date())]

        def new(t):
            e = self.ev(t, self.val())
            evs.append(e)
            return e

        if k == 1:
            c = r.choice(['straddle_end', 'straddle_end', 'convert', 'straddle_start', 'overlap'])
            dur = timedelta(days=r.choice([1, 1, 1, 2, 3, 7]))
            if c == 'straddle_end':
                e = r.choice(inr) if inr and r.random() < 0.7 else new(None)
                e['t'] = self.safe(T.end - timedelta(days=r.randint(0, dur.days - 1)))
                e['pend'] = e['t'] + dur
            elif c == 'convert':
                if not valid:
                    return None
                e = r.choice(valid)
                e['pend'] = e['t'] + dur
            elif c == 'straddle_start':
                if T.start is None:
                    return None
                j = r.randint(1, 3)
                e = new(self.safe(T.start - timedelta(days=j)))
                e['pend'] = e['t'] + timedelta(days=j + r.randint(0, 3))
            else:
                L = self.latest_in(evs)
                if L is None:
                    return None
                e = new(self.safe(L['t'].date() - timedelta(days=r.randint(1, 3))))
                e['pend'] = e['t'] + timedelta(days=r.randint(2, 6))
            return evs
        if k == 2:
            c = [e for e in valid if e['unit'] == 'c']
            if not c or 'au' not in T.M:
                return None
            e = r.choice(inr) if inr and r.random() < 0.7 else r.choice(c)
            if e['unit'] != 'c':
                return None
            e['unit'] = 'a'
            e['raw'] = alt_value(T.M, e['v'])
            return evs
        if k == 3:
            c = r.choice(['add_in', 'after_latest', 'dup'])
            if T.res == 'cond':
                e = new(self.safe(self.day(T.lo, T.end)))
            elif c == 'add_in':
                e = new(self.safe(self.day(T.lo, T.end)))
            elif c == 'after_latest':
                L = self.latest_in(evs)
                if L is None:
                    return None
                d = L['t'].date() + timedelta(days=r.randint(0, 20))
                e = new(self.safe(d, avoid_hour=L['t'].hour))
            else:
                if not valid:
                    return None
                o = r.choice(valid)
                e = new(self.safe(o['t'].date(), avoid_hour=o['t'].hour))
            e['st'] = 'eie' if (T.res == 'cond' or r.random() < 0.7) else 'cancel'
            if T.res == 'cond':
                e['code'] = r.choice(['p', 'p', 'alt'])
                e['altcode'] = r.randrange(len(T.cond['alt']))
            return evs
        if k == 4:
            if not valid:
                return None
            e = r.choice(inr) if inr and r.random() < 0.7 else r.choice(valid)
            alts = (T.M or T.drug or T.cond)['alt']
            if T.res == 'cond':
                e['code'] = 'alt' if r.random() < 0.65 else 'dual'
            else:
                e['code'] = 'alt' if alts and r.random() < 0.6 else 'dual'
            e['altcode'] = r.randrange(len(alts)) if alts else 0
            return evs
        if k == 5:
            opts = ['end_late', 'end_late', 'late_shift']
            if T.start is not None:
                opts.append('start_decoy')
            if T.base in ('latest_value', 'latest_cmp'):
                opts += ['order_trap', 'order_trap']
            c = r.choice(opts)
            if c == 'end_late':
                e = r.choice(inr) if inr and r.random() < 0.7 else new(None)
                e['t'] = self.late(T.end)
                e['wr'] = r.choice('LZ')
            elif c == 'start_decoy':
                e = new(self.late(T.start - timedelta(days=1)))
                e['wr'] = 'Z'
            elif c == 'late_shift':
                if not valid:
                    return None
                e = r.choice(valid)
                e['t'] = self.late(e['t'].date())
                e['wr'] = r.choice('LZ')
            else:
                L = self.latest_in(evs)
                if L is None:
                    return None
                others = [e for e in inr if e is not L]
                P = r.choice(others) if others and r.random() < 0.6 else new(None)
                d = L['t'].date()
                lm = r.randint(21 * 60, 23 * 60 + 40)
                L['t'] = datetime(d.year, d.month, d.day, lm // 60, lm % 60, tzinfo=LOCAL)
                L['wr'] = 'L'
                pm = r.randint(17 * 60 + 30, lm - 30)
                P['t'] = datetime(d.year, d.month, d.day, pm // 60, pm % 60, tzinfo=LOCAL)
                P['wr'] = 'Z'
            return evs
        raise ValueError(k)

    def build(self, ans, k=None, decide=False):
        for _ in range(400):
            evs = self.plain(ans)
            assert same(self.T, evaluate(self.T, evs), ans, True), 'plain build wrong'
            if k is None:
                return evs
            m = self.mutate(k, evs)
            if m is None or not no_ties(m):
                continue
            if not same(self.T, evaluate(self.T, m), ans, True):
                continue
            if decide and not flips(self.T, m, k, ans):
                continue
            if not decide and k is not None and m == evs:
                continue
            return m
        return None


def alt_value(m, v):
    """The same value written in the other unit, precise enough that it
    converts back to the value in our unit."""
    lim = 0.3 * 10 ** (-m['dec'])
    for d in range(m['adec'], 6):
        raw = round(m['to_a'](v), d)
        if d == 0:
            raw = int(raw)
        if abs(m['to_c'](raw) - v) <= lim:
            return raw
    raise RuntimeError('no alt value')


# --------------------------------------------------------------------------
# Writing FHIR resources
# --------------------------------------------------------------------------

GIVEN = ['Maria', 'James', 'Rosa', 'Daniel', 'Linda', 'Ahmed', 'Grace', 'Tomás', 'Mei', 'Robert', 'Ana',
         'Joseph', 'Patricia', 'Wei', 'Carmen', 'Michael', 'Nadia', 'Luis', 'Helen', 'Samuel', 'Fatima',
         'George', 'Elena', 'Kevin', 'Joyce', 'Ramón', 'Dorothy', 'Hiroshi', 'Lucia', 'Frank', 'Amina',
         'Victor', 'Irene', 'Peter', 'Gloria', 'Raj', 'Ruth', 'Diego', 'Martha', 'Omar']
FAMILY = ['Garcia', 'Nguyen', 'Begay', 'Smith', 'Martinez', 'Yazzie', 'Johnson', 'Lopez', 'Chen', 'Brown',
          'Hernandez', 'Patel', 'Wilson', 'Tsosie', 'Ramirez', 'Davis', 'Kim', 'Morales', 'Miller', 'Ortiz',
          'Anderson', 'Singh', 'Thomas', 'Castillo', 'Moore', 'Benally', 'Jackson', 'Reyes', 'White', 'Ali']


def fmt(t, wr):
    if wr == 'Z':
        return t.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')
    return t.astimezone(LOCAL).isoformat()


def num(x, d):
    return int(round(x)) if d == 0 else round(x, d)


class W:
    def __init__(self, T, rnd):
        self.T, self.r = T, rnd

    def rid(self):
        h = '%032x' % self.r.getrandbits(128)
        return '%s-%s-%s-%s-%s' % (h[:8], h[8:12], h[12:16], h[16:20], h[20:])

    def issued(self, base):
        cap_h = 16 if base.hour <= 16 else 23
        cap = base.replace(hour=cap_h, minute=59)
        t = min(base + timedelta(minutes=self.r.randint(5, 240)), cap)
        return t.isoformat()

    def patient(self, pid):
        r = self.r
        g = r.choice(['female', 'male'])
        return {'resourceType': 'Patient', 'id': pid,
                'identifier': [{'system': 'http://clinic.example.org/fhir/sid/mrn',
                                'value': str(r.randint(1000000, 9999999))}],
                'active': True,
                'name': [{'family': r.choice(FAMILY), 'given': [r.choice(GIVEN)]}],
                'gender': g,
                'birthDate': date(r.randint(1938, 1986), r.randint(1, 12), r.randint(1, 28)).isoformat()}

    def obs(self, pid, m, e):
        if e['code'] == 'p':
            coding = [{'system': LOINC, 'code': m['p'][0], 'display': m['p'][1]}]
        elif e['code'] == 'alt':
            a = m['alt'][e['altcode']]
            coding = [{'system': LOINC, 'code': a[0], 'display': a[1]}]
        else:
            coding = [{'system': LOCAL_OBS, 'code': m['local'][0], 'display': m['local'][1]},
                      {'system': LOINC, 'code': m['p'][0], 'display': m['p'][1]}]
        status = {'ok': 'final', 'eie': 'entered-in-error', 'cancel': 'cancelled'}[e['st']]
        catd = 'Laboratory' if m['cat'] == 'laboratory' else 'Vital Signs'
        o = {'resourceType': 'Observation', 'id': self.rid(), 'status': status,
             'category': [{'coding': [{'system': OBS_CAT, 'code': m['cat'], 'display': catd}]}],
             'code': {'coding': coding, 'text': m['local'][1]},
             'subject': {'reference': 'Patient/' + pid}}
        if e['pend'] is None:
            o['effectiveDateTime'] = fmt(e['t'], e['wr'])
        else:
            o['effectivePeriod'] = {'start': fmt(e['t'], e['wr']), 'end': fmt(e['pend'], e['wr'])}
        o['issued'] = self.issued(e['pend'] or e['t'])
        if m.get('bp'):
            q = lambda x: {'value': int(x), 'unit': 'mmHg', 'system': UCUM, 'code': 'mm[Hg]'}
            o['component'] = [
                {'code': {'coding': [{'system': LOINC, 'code': '8480-6', 'display': 'Systolic blood pressure'}]},
                 'valueQuantity': q(e['v'][0])},
                {'code': {'coding': [{'system': LOINC, 'code': '8462-4', 'display': 'Diastolic blood pressure'}]},
                 'valueQuantity': q(e['v'][1])}]
        elif e['unit'] == 'a':
            o['valueQuantity'] = {'value': e['raw'], 'unit': m['au'][1], 'system': UCUM, 'code': m['au'][0]}
        else:
            o['valueQuantity'] = {'value': num(e['v'], m['dec']), 'unit': m['u'][1], 'system': UCUM,
                                  'code': m['u'][0]}
        return o

    def enc(self, pid, e):
        phone = e['sub']
        status = {'ok': 'finished', 'eie': 'entered-in-error', 'cancel': 'cancelled'}[e['st']]
        if phone:
            cls = {'system': 'http://terminology.hl7.org/CodeSystem/v3-ActCode', 'code': 'VR', 'display': 'virtual'}
            typ = (SCT, '185317003', 'Telephone encounter (procedure)')
        else:
            cls = {'system': 'http://terminology.hl7.org/CodeSystem/v3-ActCode', 'code': 'AMB', 'display': 'ambulatory'}
            typ = self.r.choice([(SCT, '185349003', 'Encounter for check up (procedure)'),
                                 (SCT, '390906007', 'Follow-up encounter (procedure)')])
        end = e['t'] + timedelta(minutes=self.r.randint(15, 40))
        return {'resourceType': 'Encounter', 'id': self.rid(), 'status': status, 'class': cls,
                'type': [{'coding': [{'system': typ[0], 'code': typ[1], 'display': typ[2]}]}],
                'subject': {'reference': 'Patient/' + pid},
                'period': {'start': fmt(e['t'], e['wr']), 'end': fmt(end, e['wr'])}}

    def med(self, pid, drug, e):
        if e['code'] == 'p':
            coding = [{'system': RXN, 'code': drug['p'][0], 'display': drug['p'][1]}]
        elif e['code'] == 'alt':
            a = drug['alt'][e['altcode']]
            coding = [{'system': RXN, 'code': a[0], 'display': a[1]}]
        else:
            coding = [{'system': LOCAL_RX, 'code': drug['local'][0], 'display': drug['local'][1]},
                      {'system': RXN, 'code': drug['p'][0], 'display': drug['p'][1]}]
        status = {'ok': e['sub'], 'eie': 'entered-in-error', 'cancel': 'cancelled'}[e['st']]
        return {'resourceType': 'MedicationRequest', 'id': self.rid(), 'status': status, 'intent': 'order',
                'medicationCodeableConcept': {'coding': coding, 'text': drug['local'][1]},
                'subject': {'reference': 'Patient/' + pid},
                'authoredOn': fmt(e['t'], e['wr']),
                'dosageInstruction': [{'text': drug['sig']}]}

    def cond(self, pid, cnd, e, code=None):
        if code is not None:
            coding = [{'system': code[0], 'code': code[1], 'display': code[2]}]
        elif e['code'] == 'p':
            coding = [{'system': cnd['p'][0], 'code': cnd['p'][1], 'display': cnd['p'][2]}]
        elif e['code'] == 'alt':
            a = cnd['alt'][e['altcode']]
            coding = [{'system': a[0], 'code': a[1], 'display': a[2]}]
        else:
            icd = [a for a in cnd['alt'] if a[0] == ICD][0]
            coding = [{'system': icd[0], 'code': icd[1], 'display': icd[2]},
                      {'system': cnd['p'][0], 'code': cnd['p'][1], 'display': cnd['p'][2]}]
        c = {'resourceType': 'Condition', 'id': self.rid()}
        if e['st'] == 'ok':
            c['clinicalStatus'] = {'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/condition-clinical',
                                               'code': 'active', 'display': 'Active'}]}
            vs = ('confirmed', 'Confirmed')
        else:
            vs = ('entered-in-error', 'Entered in Error')
        c['verificationStatus'] = {'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/condition-ver-status',
                                               'code': vs[0], 'display': vs[1]}]}
        c['category'] = [{'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/condition-category',
                                      'code': 'problem-list-item', 'display': 'Problem List Item'}]}]
        c['code'] = {'coding': coding, 'text': coding[-1]['display']}
        c['subject'] = {'reference': 'Patient/' + pid}
        c['recordedDate'] = fmt(e['t'], e['wr'])
        return c


# --------------------------------------------------------------------------
# Questions
# --------------------------------------------------------------------------

def dwords(d):
    return '%d %s %d' % (d.day, d.strftime('%B'), d.year)


def thr_words(T):
    u = UNIT_WORDS[T.M['u'][0]]
    n = ('%.' + str(T.M['dec']) + 'f') % T.thr
    q = n + ('%' if u == '%' else ' ' + u)
    return {'ge': q + ' or higher', 'gt': 'above ' + q, 'lt': 'below ' + q}[T.op]


def question(T):
    when_asof = 'on or before %s' % dwords(T.end)
    when = ('between %s and %s' % (dwords(T.start), dwords(T.end))) if T.start else when_asof
    if T.res == 'obs':
        m = T.M
        name = m['name']
        thing = name if m.get('bp') else '%s %s' % (name, m['noun'])
        things = thing + 's'
        unitw = UNIT_WORDS[m['u'][0]]
        decw = {0: 'as a whole number', 1: 'to one decimal place', 2: 'to two decimal places'}[m['dec']]
        by = 'by then' if T.start is None else 'in that period'
        b = T.base
        if b == 'latest_value':
            if m.get('bp'):
                comp = 'systolic' if T.ext == 'sys' else 'diastolic'
                return ('What was the %s pressure of each patient\'s most recent blood pressure reading taken %s? '
                        'Give it in mm Hg as a whole number, or none if the patient had no blood pressure reading %s.'
                        % (comp, when, by))
            return ('What was each patient\'s most recent %s taken %s? Give it in %s %s, or none if the patient '
                    'had no %s %s.' % (thing, when, unitw, decw, thing, by))
        if b == 'latest_cmp':
            return ('Which patients\' most recent %s taken %s was %s? A patient with no %s %s does not meet '
                    'the rule. Answer yes or no for each patient.' % (thing, when, thr_words(T), thing, by))
        if b == 'any_cmp':
            if m.get('bp'):
                return ('Which patients had at least one blood pressure reading with a systolic pressure of %s '
                        'taken %s? Answer yes or no for each patient.' % (thr_words(T), when))
            return ('Which patients had at least one %s of %s taken %s? Answer yes or no for each patient.'
                    % (thing, thr_words(T), when))
        if b == 'any':
            return ('Which patients had at least one %s taken %s? Answer yes or no for each patient.'
                    % (thing, when))
        if b == 'count':
            return ('How many %s were taken for each patient %s? Give a whole number for each patient, '
                    '0 if there were none.' % (things, when))
        if b == 'count_cmp':
            return ('How many %s of %s were taken for each patient %s? Give a whole number for each patient, '
                    '0 if there were none.' % (things, thr_words(T), when))
        if b == 'days':
            return ('On how many different days %s did each patient have a %s taken? Give a whole number for '
                    'each patient, 0 if there were none.' % (when, thing))
    if T.res == 'enc':
        kinds = 'Every kind of visit counts: in person, by telephone or by video, as long as it took place.'
        if T.base == 'count':
            return ('How many visits did each patient have with the clinic %s? %s Give a whole number for each '
                    'patient, 0 if there were none.' % (when, kinds))
        return ('Which patients had at least one visit with the clinic %s? %s Answer yes or no for each patient.'
                % (when, kinds))
    if T.res == 'med':
        d = T.drug
        codes = [d['p'][0]] + [a[0] for a in d['alt']]
        codew = ', '.join(codes[:-1]) + ' or ' + codes[-1]
        rule = 'The clinic counts a prescription as %s when it carries one of the RxNorm codes %s.' % (d['name'], codew)
        if T.base == 'count':
            return ('How many prescriptions for %s were written for each patient %s? %s Give a whole number for '
                    'each patient, 0 if there were none.' % (d['name'], when, rule))
        return ('Which patients were prescribed %s at least once %s? %s Answer yes or no for each patient.'
                % (d['name'], when, rule))
    if T.res == 'cond':
        c = T.cond
        sct = [c['p'][1]] + [a[1] for a in c['alt'] if a[0] == SCT]
        icd = [a[1] for a in c['alt'] if a[0] == ICD]
        lw = lambda xs: xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' or ' + xs[-1]
        rule = ('The clinic counts the SNOMED CT code%s %s, or the ICD-10-CM code%s %s.'
                % ('s' if len(sct) > 1 else '', lw(sct), 's' if len(icd) > 1 else '', lw(icd)))
        return ('Which patients have a confirmed diagnosis of %s on the clinic\'s problem list that was recorded '
                '%s? %s Answer yes or no for each patient.' % (c['name'], when_asof, rule))
    raise ValueError(T.typ)


# --------------------------------------------------------------------------
# Making one task
# --------------------------------------------------------------------------

def make_task(idx, spec):
    rnd = random.Random(7919 * idx + 17)
    T = Task(idx, spec)
    bld = B(T, rnd)
    n = rnd.randint(20, 40)

    roles = []                                          # (kind of mess or None, decides?)
    for k in T.mess:
        roles += [(k, True)] * (2 if (n < 26 and len(T.mess) == 3) else 3)
        roles += [(k, False)] * rnd.randint(0, 1)
    assert n - len(roles) >= math.ceil(n / 3)
    roles += [(None, False)] * (n - len(roles))

    def candidates():
        if T.kind == 'boolean':
            c = [True, False]
            rnd.shuffle(c)
            return c
        if T.kind == 'count':
            c = [0, 1, 2, 3, 4, 5]
            rnd.shuffle(c)
            return c
        c = [bld.answer_value() for _ in range(6)]
        return c + [None]

    def random_answer():
        if T.kind == 'count':
            return rnd.choice([0, 1, 1, 2, 2, 2, 3, 3, 4, 5])
        p_none = 0.12 if T.start else 0.07
        return None if rnd.random() < p_none else bld.answer_value()

    for attempt in range(50):
        pats = []
        for k, dec in roles:
            if k is None:
                continue
            for a in candidates():
                evs = bld.build(a, k, dec)
                if evs is not None:
                    pats.append(dict(ans=a, evs=evs, k=k, decide=dec))
                    break
            else:
                raise RuntimeError('task %d: cannot build mess %d' % (idx, k))
        rest = n - len(pats)
        if T.kind == 'boolean':
            target = rnd.randint(math.ceil(n * 0.4), math.floor(n * 0.6))
            yes_left = target - sum(1 for p in pats if p['ans'])
            if not 0 <= yes_left <= rest:
                continue
            answers = [True] * yes_left + [False] * (rest - yes_left)
            rnd.shuffle(answers)
        else:
            answers = [random_answer() for _ in range(rest)]
        for a in answers:
            pats.append(dict(ans=a, evs=bld.build(a), k=None, decide=False))
        break
    else:
        raise RuntimeError('task %d: cannot balance' % idx)

    if T.kind == 'boolean':
        y = sum(1 for p in pats if p['ans'])
        assert n / 3 <= y <= 2 * n / 3, (idx, y, n)
    rnd.shuffle(pats)

    # self-check of the construction (abstract events, before writing)
    for p in pats:
        assert same(T, evaluate(T, p['evs']), p['ans'], True)
        assert no_ties(p['evs'])
        if p['decide']:
            assert flips(T, p['evs'], p['k'], p['ans'])
    for k in T.mess:
        assert sum(1 for p in pats if p['decide'] and p['k'] == k) >= 2

    # write
    w = W(T, rnd)
    res = {'Patient': [], 'Condition': [], 'Encounter': [], 'MedicationRequest': [], 'Observation': []}
    truth = {}
    noise_keys = [k for k in ('hba1c', 'weight', 'bp', 'creat', 'ldl', 'k', 'egfr', 'hr') if k != T.key]
    for p in pats:
        pid = w.rid()
        res['Patient'].append(w.patient(pid))
        a = p['ans']
        if T.kind == 'quantity' and a is not None:
            a = num(a, T.dec)
        truth[pid] = a
        for e in p['evs']:
            if T.res == 'obs':
                res['Observation'].append(w.obs(pid, T.M, e))
            elif T.res == 'enc':
                res['Encounter'].append(w.enc(pid, e))
            elif T.res == 'med':
                res['MedicationRequest'].append(w.med(pid, T.drug, e))
            else:
                res['Condition'].append(w.cond(pid, T.cond, e))
        # unrelated plain records, as a real export has them
        for _ in range(rnd.randint(0, 2)):
            nk = rnd.choice(noise_keys)
            nT = Task(0, ('latest_value', nk, dict(asof=T.end.isoformat()), []))
            nb = B(nT, rnd)
            e = nb.ev(nb.safe(nb.day(T.end - timedelta(days=900), T.end + timedelta(days=90))), nb.val())
            res['Observation'].append(w.obs(pid, M[nk], e))
        if T.res == 'med':
            for _ in range(rnd.randint(0, 2)):
                od = DRUGS[rnd.choice([d for d in DRUGS if d != T.key])]
                e = bld.ev(bld.safe(bld.day(T.end - timedelta(days=900), T.end + timedelta(days=90))))
                res['MedicationRequest'].append(w.med(pid, od, e))
        if T.res == 'cond':
            accepted = {T.cond['p'][1]} | {x[1] for x in T.cond['alt']}
            others = [c for c in OTHER_CONDS if c[1] not in accepted]
            for c in rnd.sample(others, rnd.randint(0, 2)):
                e = bld.ev(bld.safe(bld.day(T.end - timedelta(days=1500), T.end + timedelta(days=150))))
                res['Condition'].append(w.cond(pid, None, e, code=c))
    lines = []
    for typ in res:
        rnd.shuffle(res[typ])
        lines += [json.dumps(r, ensure_ascii=False) for r in res[typ]]
    assert len(lines) <= 800, (idx, len(lines))

    d = os.path.join(ROOT, 'tasks', '%02d' % idx)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'data.ndjson'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    with open(os.path.join(d, 'question.md'), 'w', encoding='utf-8') as f:
        f.write(question(T) + '\n')
    unit = T.M['u'][0] if T.kind == 'quantity' else None
    with open(os.path.join(d, 'task.json'), 'w', encoding='utf-8') as f:
        json.dump({'id': 'c%02d' % idx, 'kind': T.kind, 'unit': unit, 'tolerance': T.tol,
                   'mess': T.mess}, f, indent=2)
        f.write('\n')
    with open(os.path.join(d, 'truth.json'), 'w', encoding='utf-8') as f:
        json.dump(truth, f, indent=2)
        f.write('\n')
    return n, len(lines)


def main():
    assert len(SPECS) == 75
    for i, spec in enumerate(SPECS, 1):
        n, r = make_task(i, spec)
        print('task %02d  %-12s %-8s mess=%-9s patients=%d resources=%d'
              % (i, spec[0], spec[1] or '', ','.join(map(str, spec[3])) or '-', n, r))


if __name__ == '__main__':
    main()
