from checker.external_documents import discover,process,allowed_host
from checker.google_workspace import extract_file
from io import BytesIO
from pptx import Presentation


def test_google_presentation_discovery_and_assessment_handoff():
    state={'external_links':[],'external_done':[],'documents':[],'warnings':[]}
    url='https://docs.google.com/presentation/d/policy123/edit'
    discover(state,[(url,'Safeguarding Policy Presentation')],'school.org')
    presentation=Presentation()
    slide=presentation.slides.add_slide(presentation.slide_layouts[6])
    shape=slide.shapes.add_textbox(10,10,400,100)
    shape.text='Approved September 2026. Next review September 2027. Designated safeguarding lead.'
    buf=BytesIO();presentation.save(buf)
    def fake_downloader(source):
        kind,pages=extract_file(buf.getvalue())
        return {'url':source,'kind':kind,'pages':pages,'text':' '.join(pages).lower()}
    assert process(state,downloader=fake_downloader)==1
    assert state['documents'][0]['kind']=='PPTX'
    assert 'September 2027' in state['documents'][0]['pages'][0]
    assert state['documents'][0]['title']=='Safeguarding Policy Presentation'


def test_google_sheets_discovered():
    state={'external_links':[],'external_done':[]}
    discover(state,[('https://docs.google.com/spreadsheets/d/abc/edit','Policy review schedule')],'school.org')
    assert state['external_remaining']==1


def test_microsoft_host_remains_supported():
    assert allowed_host('school.sharepoint.com')
    assert allowed_host('1drv.ms')
