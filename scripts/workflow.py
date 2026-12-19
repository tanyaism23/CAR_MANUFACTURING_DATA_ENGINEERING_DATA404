"""Generate the versioned Amazon States Language definition."""

import json
from pathlib import Path


def definition(ec2=False):
    states = {}
    retry = [
        {
            "ErrorEquals": [
                "Lambda.ServiceException",
                "Lambda.AWSLambdaException",
                "Lambda.SdkClientException",
                "Lambda.TooManyRequestsException",
                "Glue.ConcurrentRunsExceededException",
            ],
            "IntervalSeconds": 5,
            "MaxAttempts": 2,
            "BackoffRate": 2,
        }
    ]

    def task(name, resource, params, target=None, result=None):
        step = dict(
            Type="Task",
            Resource=resource,
            Parameters=params,
            ResultPath=result,
            TimeoutSeconds=1500 if "glue:" in resource else 300,
            Retry=retry,
        )
        if target:
            step["Next"] = target
            step["Catch"] = [
                dict(
                    ErrorEquals=["States.ALL"],
                    ResultPath="$.failure",
                    Next="RecordFailure",
                )
            ]
        else:
            step["End"] = True
        states[name] = step

    common = {"batch.$": "$.batch", "run.$": "$$.Execution.Name"}
    function = "${controller}"
    task("Initialize", function, dict(common, action="start"), "Replay", "$")
    states["Replay"] = dict(
        Type="Choice",
        Choices=[
            dict(Variable="$.replay", BooleanEquals=True, Next="VerifySilver"),
            dict(Variable="$.test", BooleanEquals=True, Next="VerifySilver"),
        ],
        Default="Silver",
    )
    for name, job, target in [
        ("Silver", "silver", "VerifySilver"),
        ("Gold", "gold", "Commit"),
    ]:
        task(
            name,
            "arn:aws:states:::glue:startJobRun.sync",
            {
                "JobName": "${" + job + "}",
                "Arguments": {"--batch.$": "$.batch", "--run.$": "$.run"},
            },
            target,
        )
    task(
        "VerifySilver",
        function,
        dict(common, action="verify", **{"source_run.$": "$.source_run"}),
        "GoldEnabled",
    )
    states["GoldEnabled"] = dict(
        Type="Choice",
        Choices=[
            {
                "And": [
                    dict(Variable="$.full", BooleanEquals=True),
                    dict(Variable="$.replay", BooleanEquals=False),
                ],
                "Next": "Gold",
            }
        ],
        Default="Commit",
    )
    task(
        "Commit",
        function,
        dict(common, action="commit", **{"replay.$": "$.replay"}),
        "Publish",
    )
    task("Publish", function, dict(common, action="finish"), "Done", "$")
    states["Publish"]["Retry"] = [
        dict(ErrorEquals=["States.ALL"], IntervalSeconds=10, MaxAttempts=1)
    ]
    states["Done"] = {"Type": "Succeed"}
    task(
        "RecordFailure",
        function,
        dict(common, action="fail", **{"error.$": "$.failure"}),
        "Failed",
    )
    del states["RecordFailure"]["Catch"]
    states["Failed"] = {"Type": "Fail", "Error": "BatchFailed"}
    if ec2:
        for name in ["Replay","Silver","Gold","GoldEnabled"]:
            del states[name]
        states["Initialize"]["Next"]="RunSpark"
        task("RunSpark",function,dict(common,action="launch"),"WaitForSpark","$.command")
        states["WaitForSpark"]=dict(Type="Wait",Seconds=8,Next="CheckSpark")
        task("CheckSpark",function,dict(common,action="poll",**{"id.$":"$.command.id"}),"Completed","$.check")
        states["Completed"]=dict(Type="Choice",Choices=[dict(Variable="$.check.done",BooleanEquals=True,Next="VerifySilver")],Default="WaitForSpark")
        states["VerifySilver"]["Next"]="Commit"
    return dict(StartAt="Initialize", TimeoutSeconds=4500, States=states)


if __name__ == "__main__":
    Path("orchestration/ec2.asl.json").write_text(json.dumps(definition(True),indent=2)+"\n")
    Path("orchestration/state_machine.asl.json").write_text(
        json.dumps(definition(), indent=2) + "\n"
    )
