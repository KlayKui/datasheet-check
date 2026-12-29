"""Unit tests. No writes to the inputs."""
import sys,unittest,json,tempfile,shutil,sqlite3
from pathlib import Path
home=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(home/'.agents/skills/datasheet-check/scripts'))
import project_check as pc

class Check(unittest.TestCase):
    def test_indirect(self):
        r=pc.gpio_calls('x.GPIO_Mode=GPIO_Mode_IPU; x.GPIO_Pin = MASK | GPIO_Pin_8; GPIO_Init(GPIOB,&x);','#define MASK GPIO_Pin_6')
        self.assertEqual(r[0]['pins'],['PB6','PB8'])
    def test_ambiguous(self):
        r=pc.gpio_calls('x.GPIO_Pin=BIT; GPIO_Init(GPIOA,&x);','#define BIT GPIO_Pin_2\n#define BIT GPIO_Pin_3')
        self.assertEqual(r[0]['pins'],[])
    def test_comments(self):
        s=pc.strip('/*\n f(x); */\n if(f(x))return 1;\n // f(x);\n f(x);')
        self.assertEqual(list(pc.standalone(s,['f'])),[('f',5)])
    def test_conditional(self):
        self.assertFalse(pc.gpio_calls('#if 0\nGPIO_Init(GPIOA,&s);\n#endif'))
    def test_wrong_direction(self):
        d={'mapping':{'CLOCK':{'gpio':'PB8'},'DATA':{'gpio':'PB9'}}}
        code='#define SCL PBout(9)\n#define SDA PBout(8)'
        self.assertEqual(set(['PB8','PB9']),{v['gpio'] for v in d['mapping'].values()})
        for key,n in [('SCL','CLOCK'),('SDA','DATA')]:
            self.assertEqual(pc.signal_check(['h',key,n],{'h':code},d)['status'],'不同')
    def test_missing_mapping(self):
        self.assertEqual(pc.signal_check(['h','CLK','X'],{'h':'#define CLK PBout(9)'},{'mapping':{}})['status'],'待核')
    def test_excluded(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'x.uvprojx'
            f.write_text('<Project><Targets><Target><Groups><Group><Files><File><FilePath>A.c</FilePath><FileOption><CommonProperty><IncludeInBuild>0</IncludeInBuild></CommonProperty></FileOption></File><File><FilePath>B.c</FilePath></File></Files></Group></Groups></Target></Targets></Project>')
            self.assertEqual(list(pc.keil(f)[2]),['B.c'])
    def test_multiple_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'a.uvprojx'
            p.write_text('<Project><Targets><Target/><Target/></Targets></Project>')
            with self.assertRaises(ValueError):pc.keil(p)

if __name__=="__main__": unittest.main()
