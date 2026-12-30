%% SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
%%
%% PURPOSE: What a page of this port includes to find its modules. A page is
%%          an escript under 'TEST'; it needs the parser of this repository
%%          (this directory) and hwut's runner, which the installed hwut
%%          writes into 'build/support/erlang' ('adm/support.sh erlang').
%%          Both are compiled into their 'ebin' where a beam is missing or
%%          older than its source, by the Makefile beside the sources.
%%
%%              -include("../hwucon_boot.hrl").
%%              main(Argv) -> hwucon_boot(), ...

%% RETURN: ok; the parser's and the runner's beams stand and are on the code
%%         path. Halts with status 1 where one could not be built, what the
%%         build said on the standard error.
hwucon_boot() ->
    Port    = filename:dirname(filename:dirname(filename:absname(escript:script_name()))),
    Root    = filename:dirname(filename:dirname(Port)),
    Support = filename:join([Root, "build", "support", "erlang", "erlang"]),
    filelib:is_dir(Support) orelse
        hwucon_boot_run("sh", [filename:join([Root, "adm", "support.sh"]), "erlang"]),
    lists:foreach(fun(Directory) ->
                          hwucon_boot_stale(Directory) andalso
                              hwucon_boot_run("make", ["-s", "-C", Directory, "all"]),
                          true = code:add_patha(filename:join(Directory, "ebin"))
                  end, [Support, Port]),
    ok.

%% RETURN: true, a module of 'Directory' has no beam in its 'ebin', or one
%%         older than its source or than a header of the directory; false,
%%         every beam is up to date.
hwucon_boot_stale(Directory) ->
    Ebin   = filename:join(Directory, "ebin"),
    Header = lists:max([0 | [filelib:last_modified(H)
                             || H <- filelib:wildcard(filename:join(Directory, "*.hrl"))]]),
    lists:any(fun(Source) ->
                      Beam  = filename:join(Ebin, filename:basename(Source, ".erl") ++ ".beam"),
                      Built = filelib:last_modified(Beam),
                      Built == 0 orelse Built < filelib:last_modified(Source) orelse Built < Header
              end, filelib:wildcard(filename:join(Directory, "*.erl"))).

%% RETURN: true, 'Program' ran with 'Arguments' and ended with status 0.
%%         Halts with status 1 otherwise, what it said on the standard error.
hwucon_boot_run(Program, Arguments) ->
    Port = open_port({spawn_executable, os:find_executable(Program)},
                     [{args, Arguments}, exit_status, stderr_to_stdout, binary]),
    hwucon_boot_wait(Port, []).

hwucon_boot_wait(Port, Said) ->
    receive
        {Port, {data, Data}}     -> hwucon_boot_wait(Port, [Said, Data]);
        {Port, {exit_status, 0}} -> true;
        {Port, {exit_status, _}} -> io:put_chars(standard_error, Said), halt(1)
    end.
