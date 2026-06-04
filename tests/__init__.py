"""回归测试包。

按模块组织：
- test_shared.py        shared 模块（schemas, topics）
- test_scheduler.py     任务调度器
- test_detector.py      检测器（PC mock + factory）
- test_camera.py        摄像头数据源
- test_video_server.py  视频流服务
- test_end_to_end.py    端到端（mock detector 跑几帧）

每次修改代码后必跑：pytest -v
"""
