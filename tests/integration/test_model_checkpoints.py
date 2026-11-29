"""Optional real model/GPU smoke tests; run on a provisioned model worker."""
import os, pytest
pytestmark=pytest.mark.skipif(os.getenv("RUN_MODEL_INTEGRATION")!="1",reason="requires downloaded model checkpoints")
torch=pytest.importorskip("torch")
pytestmark=pytest.mark.skipif(os.getenv("RUN_MODEL_INTEGRATION")!="1" or not torch.cuda.is_available(),
                              reason="requires RUN_MODEL_INTEGRATION=1 and a CUDA GPU")

def test_chronos2_checkpoint_forecast():
    import numpy as np, pandas as pd
    from app.enterprise_forecasting import _chronos2
    frame=pd.DataFrame({"y":np.sin(np.arange(128)/8),"x":np.cos(np.arange(128)/10)},index=pd.date_range("2025-01-01",periods=128,freq="D"))
    result=_chronos2(frame,"y",["x"],5)
    assert len(result["forecast"])==5 and len(result["lower"])==5 and len(result["upper"])==5

@pytest.mark.skipif(os.getenv("TIMESFM3_NONCOMMERCIAL_ACK")!="true",reason="TimesFM 3 self-hosted weights are non-commercial")
def test_timesfm3_checkpoint_forecast():
    import numpy as np, pandas as pd
    from app.enterprise_forecasting import _timesfm3
    frame=pd.DataFrame({"y":np.sin(np.arange(128)/8),"x":np.cos(np.arange(128)/10)},index=pd.date_range("2025-01-01",periods=128,freq="D"))
    result=_timesfm3(frame,"y",["x"],5)
    assert len(result["forecast"])==5

def test_moirai2_checkpoint_forecast():
    import numpy as np, pandas as pd
    from app.enterprise_forecasting import _moirai2
    frame=pd.DataFrame({"y":np.sin(np.arange(128)/8)},index=pd.date_range("2025-01-01",periods=128,freq="D"))
    result=_moirai2(frame,"y",5)
    assert len(result["forecast"])==5 and len(result["lower"])==5 and len(result["upper"])==5
