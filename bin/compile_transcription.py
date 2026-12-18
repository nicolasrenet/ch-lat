#!/usr/bin/env python3

# nprenet@gmail.com
# 10/2026

"""
From a single transcription file where each abbreviated form is encoded as `[<what you read>|<what you see>]`
(eg. '[communitam|%munita%]'), generate 2 files, with expanded and abbreviated transcriptions, respectively. 

+ It enforces the assumption that annotations have been made mostly at word-level, even 
  though either the left or the right side ([<...>|) may contain explicit 'blank' characters ('_'): 
  that stand for transcriber-added and transcriber-removed spaces, respectively. They should not be used
  as separators between two annotation.
  Corollary: no `<what you read>|<what you see>` pair should contain a space.
+ Spaces are normalized.
+ All possible, unambiguous syntactic variations of annotations are handled:
  - [abc|cde], [abc|cde, abc|cde, abc|cde] →  'abc', 'cde'
  - [abc, [abc|, [abc|], abc| → 'abc', ''
  - cde], |cde], [|cde], |cde → '', 'cde'
  Note that some of these patterns don't have a well-defined meaning or are 
  problematic at best: '[abc|]' reads 'abc' out of nothing, '[|def]' reads 
  nothing from 'def' (in this case, '[$$$|def]' may be better), ...
+ Minimal dependencies: the file format can be anything where each transcripted document line is stored on its
  own line (eg. '"text": "..."' in JSON, or '<Unicode>...</Unicode>'). JSON is the default; PageXML is available
  as an option; additionally, a regexp pattern (with 1 group representing the transcription text portion of the
  line) may be passed for custom formats.

Input string:
    "sigilli [nostri_communitam|n%ri%munita%   [dedimus| quod| ape%det] Actu%]  anno |domi] Mo cco lxo ixo "

Expanded string:
    "sigilli nostri_communitam dedimus quod anno Mo cco lxo ixo"

Abbreviated string:
    "sigilli n%ri%munita% ape%det Actu% anno domi Mo cco lxo ixo"

TODO:
    - for ease of use and testing and to minimize dependencies, the script relies on line-based 
      transformations, with apppropriate filters for the transcription line in the format of
      choice---a more robust approach would parse the JSON or Page file.
    - compare with pre-GT files for
      + incomplete lines (bug in annotation tool)
      + removed uncertainty marks ($)
    - add processing description to "comment" key

"""

from pathlib import Path
import sys
import argparse
import re
import pytest
import logging
from segtformats import segtformats as sgf

logger = logging.getLogger(__name__)

class AnnotationSyntaxError( Exception ):
    pass

def normalize( input_line): 
    # removing parentheses (rare: ask Johannes)
    input_line = re.sub(r'[()]', '', input_line)
    # transcriber-added spaces (_) handled as regular spaces
    #return re.sub(r'[\s_]+', ' ', input_line.strip())
    return re.sub(r'[\s]+', ' ', input_line.strip())


pipe_separated_annotation_pattern = re.compile( r'\[?([^|\[\s]*)\|([^|\]\s]*)\]?-?' )
parenthesized_content_pattern = re.compile(r'\([^)]+\)')
parentheses_pattern = re.compile(r'[()]')
stuck_bracket_l, stuck_bracket_r = r'[^ ]\[', r'\][^ ]'
dbl_pipe, dbl_bracket_l, dbl_bracket_r = r'\|\|', r'\[\[', r'\]\]'
ambiguous_brackets = r'\[[^|]*\]'
faulty_annotation_pattern = re.compile(r'({})'.format('|'.join( [
    stuck_bracket_l, stuck_bracket_r, 
    dbl_pipe, dbl_bracket_l, dbl_bracket_r, 
    ambiguous_brackets ])))


def compile_annotations( input_line, location_dict={} ):
    """
    Split the line into a pair of strings: ( <abbreviated string>, <expanded strings>)
    """
    words = normalize( input_line ).split(' ')
    lefts, rights = [], []
    incompletes = []
    for w in words:#[(1 if skip_first else 0):]:
        try: 
            left, right = '', ''
            if w.find('|') >= 0:
                left, right = re.sub( pipe_separated_annotation_pattern, r'\1|\2', w).split('|')
            elif w[0]=='[':
                left, right = w[1:], ''
                incompletes.append( w )
            elif w[-1]==']':
                left, right = '', w[:-1]
                incompletes.append( w )
            else:
                left, right = w, w
        except ValueError as e:
            raise ValueError(f"{e} {w}")
        lefts.append( left )
        rights.append( right )
    if incompletes:
        logger.debug("Incomplete patterns" + (f" in {location_dict['filename']}:{location_dict['line_no']}" if location_dict else "") + f": {incompletes}" )
    return (' '.join( [ l for l in lefts if l ]), ' '.join([r for r in rights if r])) 
        

def normalize_annotations( input_line ):
    """
    Return a pair of strings: ( <string with normalized annotations>, <original string> )
    """
    words = normalize( input_line ).split(' ')
    lefts, rights = [], []
    for w in words:
        try: 
            left, right = '', ''
            if w.find('|') >= 0:  
                left, right = re.sub( pipe_separated_annotation_pattern, r'\1|\2', w).split('|')
                lefts.append( '[{}|{}]'.format( left, right ))
            elif w[0]=='[':
                left, right = w[1:], ''
                lefts.append( '[{}|{}]'.format( left, right ))
            elif w[-1]==']':
                left, right = '', w[:-1]
                lefts.append( '[{}|{}]'.format( left, right ))
            else:
                lefts.append(w)
            rights.append(w)
        except ValueError as e:
            raise ValueError(f"{e} {w}")
    return (' '.join( lefts ), ' '.join( rights )) 


def line_match_to_parts( pattern_match, group_count ):
    if group_count == 3:
        return transcription_match.groups()
    elif group_count == 2:
        return (*transcription_match.groups(), '')
    elif group_count == 1:
        return ('', transcription_match.group(1), '')
    return ('', transcription_match.group(0), '')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("input_files", nargs='+', help="Input file. The transcription lines to be processed are determined by (in the order of precedence) (1) the detected format (JSON or Page) (2) the --input_format option ('json' or 'page')  (3) the --line_pattern option. For standard input, pass '-' as the sole input file; a line in the standard input that does not match a transcription line is kept unchanged; use the --input_format option to choose a built-in line pattern or provide your own with --line_pattern; by default all standard input lines match.")
    parser.add_argument("--output_dir", help="Alternate directory for the output files (default: the input file's parent)", default='')
    parser.add_argument("--abbreviate", action='store_true', help="Generate the abbreviated version of the transcription lines.")
    parser.add_argument("--expand", action='store_true', help="Generate the expanded version of the transcription lines.")
    parser.add_argument("--parallel", action='store_true', help="Generate a plain text, line-by-line parallel output of the expanded and abbreviated transcriptions on 2 columns.")
    parser.add_argument("--plain", action='store_true', help="A format modifier, that skips over any non-transcription line, in order to generate a plain text version for the flavours (abbreviated and/or expanded) chosen.")
    parser.add_argument("--normalize_annotations", action='store_true', help="Rewrite every annotation in redundant form ([...|...]); standard output only.")
    parser.add_argument("--expanded_suffix", help="Suffix to be added to the expanded transcription output file before the input suffix.", default=".exp")
    parser.add_argument("--abbreviated_suffix", help="Suffix to be added to the abbreviated transcription output file before theinput suffix.", default=".abr")
    parser.add_argument("--keep_parenthesized_content", action='store_true', help="Parenthesised content is for insertion or interlinear content that is to be ignored: use this option to include it.")
    parser.add_argument("--input_format", choices=['json','page',''],help="File input format: to be used when processing standard input (when processing file, the format is autodetected).", default='')
    parser.add_argument("--line_pattern", help="A custom pattern to detect the transcription line and to isolate the relevant part in it. Use 3 capturing groups for better output control (before, content, after). With 2, 1 or 0 capturing groups, the transcription content is matched in groups 2, 1, and 0, respectively.", default='')
    parser.add_argument("--standard_output", action='store_true', help="Use standard output only.") 
    parser.add_argument("--width", type=int, default=0, help="Only with --parallel and --plain: limit column width to <width>.") 
    parser.add_argument("--overwrite_existing", action='store_true', help="Overwrite existing files with output.")
    parser.add_argument("--stats", action='store_true', help="Display basic statistics on transcriptions (lines, words, and characters.")
    parser.add_argument("--enforce_syntax", action='store_true', help="Abort file processing on syntactically incorrect annotations.")
    parser.add_argument("--check_syntax", action='store_true', help="Check all annotations for syntax errors; no action performed.")
    parser.add_argument("--verbosity", choices=[0,1,2], help="Verbosity: 0=ERROR, 1=INFO, 2=DEBUG", type=int, default=1)

    args=parser.parse_args()

    logging.basicConfig(level=[logging.ERROR, logging.INFO, logging.DEBUG][args.verbosity])
    
    # default line transcription pattern is JSON
    json_line_pattern = re.compile(r'(^\s*"text":\s+")([^"]+)(".*)$')
    page_line_pattern = re.compile( r'(^\s*<Unicode>)([^<]+)(</Unicode.*)$' )
    line_transcription_pattern = json_line_pattern

    flavors = {'exp': bool(args.expand), 'abr': bool(args.abbreviate), 'prl': bool(args.parallel) }
    if not (args.abbreviate or args.expand or args.parallel or args.check_syntax or args.normalize_annotations):
        logger.error("Use one or more of the --expand, --abbreviate, and --parallel options to choose the output flavours.")
        sys.exit()

    stats={"exp": {"lines": 0, "words": 0, "chars": 0}, "abr": {"lines": 0, "words": 0, "chars": 0} }

    def filter_line( line_content, filename ):
        """
        Filter a transcription content (not an entire line) and return a tuple with 
        + the expanded content
        + the abbreviated content
        What to do with it (separate file or 2-cols layout) is not the concern here.
        """
        if args.enforce_syntax or args.check_syntax:
            annotation_errors = faulty_annotation_pattern.findall( line_content )
            if annotation_errors:
                logger.debug("ANNOTIONERROR")
                raise AnnotationSyntaxError(f"{annotation_errors}")
        if args.check_syntax:
            return ()
        try:
            stats['exp']['lines']+=1
            stats['abr']['lines']+=1

            if args.normalize_annotations:
                rewritten_content, original_content = normalize_annotations( line_content )
                logger.debug(f"rewritten_content={rewritten_content}, original_content={original_content}")
                return ( rewritten_content, original_content )
            else:
                expanded_content, abbreviated_content = compile_annotations( line_content, {'filename': Path(filename), 'line_no': stats['exp']['lines']} ) 
            for flavour, line_content in (("exp", expanded_content), ("abr", abbreviated_content)):
                stats[flavour]['words']+= len(content.split(' '))
                stats[flavour]['chars']+= len(list(content))
            return (expanded_content, abbreviated_content)
        except ValueError as e:
            logger.error(f"{e}: {filename}:{stats['exp']['lines']}")
            return tuple()

    ########################
    # Stream processing: standard input to output
    if args.input_files[0] == '-':
        expanded_lines, abbreviated_lines = [], []
        if args.input_format == 'page':
            line_transcription_pattern = page_line_pattern
        elif args.input_format == 'json':
            line_transcription_pattern = json_line_pattern
        elif args.line_pattern:
            line_transcription_pattern = re.compile( args.line_pattern )
            if line_transcription_pattern.groups > 3:
                raise ValueError(f"The --line_pattern argument can have at most 3 capturing groups (before, content, after)!")
        else:
            line_transcription_pattern = re.compile('^()(.+)()$')
        for line in sys.stdin:
            transcription_match = line_transcription_pattern.match( line ) 
            if transcription_match:
                expanded_line, abbreviated_line = line.rstrip(), line.rstrip()
                expanded_line_plain, abbreviated_line_plain = line.rstrip(), line.rstrip()
                before, content, after = line_match_to_parts( transcription_match, line_transcription_pattern.groups )

                # if parenthesized content is kept, only the parenthesis chars '(', ')' are skipped
                content = re.sub( parenthesized_content_pattern if args.keep_parenthesized_content else parentheses_pattern, '', content )
                try:
                    compiled_pair = filter_line( content, '-' )
                except AnnotationSyntaxError as e:
                    logger.error(f"{input_file}: line {idx}: {e}.")
                    if args.enforce_syntax:
                        logger.error("Abort processing.")
                        failed = True
                        break
                if compiled_pair:
                    if args.check_syntax:
                        continue
                    if args.normalize_annotations:
                        print(compiled_pair[0], end='')
                        continue
                    exp_line_plain, abbr_line_plain =  compiled_pair
                    expanded_line, abbreviated_line = before + exp_line_plain + after, before + abbr_line_plain + after
                default_expanded_line, default_abbreviated_line = expanded_line, abbreviated_line
                if args.plain:
                    default_expanded_line, default_abbreviated_line = exp_line_plain, abbr_line_plain
                if flavors['exp']:
                    print(default_expanded_line)
                if flavors['abr']:
                    print(default_abbreviated_line)
                if flavors['prl']:
                    if args.width:
                        print( f"{exp_line_plain[:args.width]}...\t{abbr_line_plain[:args.width]}...")
                    else:
                        print(f"{exp_line_plain}\t{abbr_line_plain}")
            else:
                print(line, end='')
        sys.exit()

    ##################################
    # File processing
    for input_file in args.input_files:
        if not Path( input_file ).exists():
            logger.info(f'{input_file} does not exist. Abort.')
            sys.exit()
        input_format = sgf.get_format( input_file )
        logger.info(f"Detected input format {input_format}: '--input_format' parameter ({args.input_format}) will be ignored.")
        if input_format == sgf.SegFormat.PAGE:
            line_transcription_pattern = page_line_pattern
        elif input_format == sgf.SegFormat.Unknown:
            if args.line_pattern:
                line_transcription_pattern = re.compile( args.line_pattern )
                if line_transcription_pattern.groups > 3:
                    raise ValueError(f"The --line_pattern argument can have at most 3 capturing groups (before, content, after)!")
            else:
                logger.info("Unknown format detected: use the '--line_pattern' option to specify the transcription line pattern. Abort processing.")
                sys.exit()

        expanded_file_name = re.sub(r'(\.[a-z]+)?\.([a-z]+)$', r'{}\1.\2'.format( args.expanded_suffix ), input_file )
        abbreviated_file_name = re.sub(r'(\.[a-z]+)?\.([a-z]+)$', r'{}\1.\2'.format( args.abbreviated_suffix ), input_file )
        parallel_file_name = re.sub(r'([^.]+)\..+', r'\1.tsv', input_file )
        expanded_plain_file_name = Path( parallel_file_name ).with_suffix(f'{args.expanded_suffix}.txt')
        abbreviated_plain_file_name = Path( parallel_file_name ).with_suffix(f'{args.abbreviated_suffix}.txt')
        if args.output_dir:
            output_path = Path(args.output_dir)
            if not output_path.exists():
                logger.error("Output directory {args.output_dir} does not exist! Abort.")
                sys.exit()
            expanded_file_name = output_path.joinpath( Path( expanded_file_name ).name)
            abbreviated_file_name = output_path.joinpath( Path( abbreviated_file_name ).name)
        if args.plain:
            expanded_file_name = str(Path(expanded_file_name).with_suffix('.txt'))
            abbreviated_file_name = str(Path(abbreviated_file_name).with_suffix('.txt'))
        
        output_file_logstrings = []
        if flavors['exp']:
            output_file_logstrings.append( expanded_file_name )
        if flavors['abr']:
            output_file_logstrings.append( abbreviated_file_name )
        if flavors['prl']:
            output_file_logstrings.append( parallel_file_name )
        logger.info(f"\n\n{input_file} →  {', '.join(output_file_logstrings) if not args.standard_output else '-'}")

        failed = False
        # store all lines of the original file (including non-transcription lines)
        expanded_lines, abbreviated_lines = [], []
        # store only transcription lines (for plain and parallel format)
        expanded_plain, abbreviated_plain = [], []
        with open( input_file ) as if_both:
            for idx, line in enumerate( if_both ):
                transcription_match = line_transcription_pattern.match( line ) 
                if transcription_match:
                    before, content, after = line_match_to_parts( transcription_match, line_transcription_pattern.groups )
                    # if parenthesized content is kept, only the parenthesis chars are skipped
                    content = re.sub( parenthesized_content_pattern if args.keep_parenthesized_content else parentheses_pattern, '', content )
                    try:
                        compiled_pair = filter_line( content, input_file )
                    except AnnotationSyntaxError as e:
                        logger.error(f"{input_file}: line {idx}: {e}.")
                        if args.enforce_syntax:
                            logger.error("Abort processing.")
                            failed = True
                            break
                    if compiled_pair:
                        exp_line, abbr_line =  compiled_pair
                        expanded_lines.append( before + exp_line + after )
                        abbreviated_lines.append( before + abbr_line + after )
                        expanded_plain.append( exp_line )
                        abbreviated_plain.append( abbr_line )
                        if args.normalize_annotations:
                            print( expanded_lines[-1] )
                elif args.normalize_annotations:
                    print(line.rstrip())
                else:
                    expanded_lines.append( line.rstrip() )
                    abbreviated_lines.append( line.rstrip() )

        if failed or args.check_syntax or args.normalize_annotations:
            continue

        default_expanded, default_abbreviated = expanded_lines, abbreviated_lines
        if args.plain:
            default_expanded, default_abbreviated = expanded_plain, abbreviated_plain

        if flavors['exp']:
            if args.standard_output:
                for l in default_expanded:
                    print(l)
            else:
                if Path(expanded_file_name).exists() and not args.overwrite_existing:
                    logger.warning(f"Output file {expanded_file_name} exists: skipping.")
                    continue
                with open(expanded_file_name, 'w') as of_exp:
                    for l in default_expanded:
                        of_exp.write( l )

        if flavors['abr']:
            if args.standard_output:
                for l in default_abbreviated:
                    print(l)
            else:
                if Path(abbreviated_file_name).exists() and not args.overwrite_existing:
                    logger.warning(f"Output file {abbreviated_file_name} exists: skipping.")
                    continue
                with open( abbreviated_file_name, 'w') as of_abr:
                    for l in default_abbreviated:
                        of_abr.write( l )

        if flavors['prl']:
            if args.standard_output:
                for exp_line, abbr_line in zip( expanded_plain, abbreviated_plain ):
                    if args.width:
                        print( f"{exp_line[:args.width]}...\t{abbr_line[:args.width]}...")
                    else:
                        print(f"{exp_line}\t{abbr_line}")
            else:
                if Path(parallel_file_name).exists() and not args.overwrite_existing:
                    logger.warning(f"Output file {parallel_file_name} exists: skipping.")
                    continue
                with open( parallel_file_name, 'w') as of_prl:
                    for exp_line, abbr_line in zip( expanded_plain, abbreviated_plain ):
                        if args.width:
                            of_prl.write( f"{exp_line[:args.width]}...\t{abbr_line[:args.width]}...\n")
                        else:
                            of_prl.write( f"{exp_line}\t{abbr_line}\n" )

        if args.stats:
            print("-------------------------------------")
            print("\t\tLines\tWords\tChars")
            print("Expanded\t{}\t{}\t{}".format(
                                stats['exp']['lines'],
                                stats['exp']['words'],
                                stats['exp']['chars']))
            print("Abbreviated\t{}\t{}\t{}".format(
                                stats['abr']['lines'],
                                stats['abr']['words'],
                                stats['abr']['chars']))
## Tests
                
@pytest.mark.parametrize("input_str, expected_left, expected_right",
                         [
                             ("sigilli [nostri|n%ri [communitam|%munitam   [dedimus|dedim% [quod|qd% apendet [Actum|Actu%  anno [domini|domi Mo cco lxo ixo ", "sigilli nostri communitam dedimus quod apendet Actum anno domini Mo cco lxo ixo", "sigilli n%ri %munitam dedim% qd% apendet Actu% anno domi Mo cco lxo ixo"),
                             ("westvalo in Stain [plebano|plbn%o [magistro|mg%is [Nycolao|Nycol% de Pyeska [Iur$$perico|Iur%pico Ortolf [Johannes|Johne% [Pernher|Pnh% [sacerdotibus|sac%dotib% [nostris|n%ris",
                              "westvalo in Stain plebano magistro Nycolao de Pyeska Iur$$perico Ortolf Johannes Pernher sacerdotibus nostris", 
                              "westvalo in Stain plbn%o mg%is Nycol% de Pyeska Iur%pico Ortolf Johne% Pnh% sac%dotib% n%ris"), 
                             ("[et|% Rogatis In [Cuius|Cui Rei [testimonio|testio%m plenius [presentes|p%ntes [litteras|lra%s [dedimus|dedim% [nostro|n%ro [pendenti|pend%nti",
                              "et Rogatis In Cuius Rei testimonio plenius presentes litteras dedimus nostro pendenti",
                              "% Rogatis In Cui Rei testio%m plenius p%ntes lra%s dedim% n%ro pend%nti"),
                             ("[communitam|%munita%]", "communitam", "%munita%"), # [abc|def]
                             ("[communitam|%munita%", "communitam", "%munita%"), # [abc|def
                             ("communitam|%munita%]", "communitam", "%munita%"), # abc|def]
                             ("communitam|%munita%", "communitam", "%munita%"), # abc|def
                             ('[et_inconvulsa|%ico%vulsa', 'et_inconvulsa', '%ico%vulsa'),])
def test_complete_patterns(input_str, expected_left, expected_right):

    left, right = compile_annotations( input_str )
    assert left == expected_left
    assert right== expected_right



@pytest.mark.parametrize("input_str, expected_left, expected_right",
                         [
                             ("sigilli [nostri_| [communitam|%munita%   [dedimus| quod| ape%det] Actu%]  anno |domi] Mo cco lxo ixo ", "sigilli nostri_ communitam dedimus quod anno Mo cco lxo ixo", "sigilli %munita% ape%det Actu% anno domi Mo cco lxo ixo"),
                             ("[communitam", "communitam", ""), # [exp
                             ("[communitam|", "communitam", ""), # [exp|
                             ("[communitam|]", "communitam", ""), # [exp|]
                             ("communitam|", "communitam", ""), # exp|
                             ("|%munita%", "", "%munita%"), # |exp
                             ("|%munita%]", "", "%munita%"), # |exp]
                             ("[|%munita%]", "", "%munita%"), # [|exp]
                             ("%munita%]", "", "%munita%"), # exp]
                         ])
def test_incomplete_patterns(input_str, expected_left, expected_right):

    left, right = compile_annotations( input_str )
    assert left == expected_left
    assert right== expected_right


@pytest.mark.parametrize("input_str, expected_left, expected_right",
                         [
                             ('[mines_gnadigen_herrn|msgh%en $ die jurisdiktion auf den beide', 
                              'mines_gnadigen_herrn $ die jurisdiktion auf den beide', 
                              'msgh%en $ die jurisdiktion auf den beide'),
                             ('sicut in [literis|l%ris suis [infrascriptis|infrasciptis lucidius pleniusque [declarabitur|declarabitr Diligenter [inspicerem|inspic%em ac [legerem|leg%em [ipsorumque|ip%or%_q% tenorem fideliter', 
                              'sicut in literis suis infrascriptis lucidius pleniusque declarabitur Diligenter inspicerem ac legerem ipsorumque tenorem fideliter', 
                              'sicut in l%ris suis infrasciptis lucidius pleniusque declarabitr Diligenter inspic%em ac leg%em ip%or%_q% tenorem fideliter'),
                             ])
def test_transcriber_spaces( input_str, expected_left, expected_right):

    left, right = compile_annotations( input_str )
    assert left == expected_left
    assert right== expected_right


@pytest.mark.parametrize("input_str, expected_normalized, expected_orig",
                         [
                             ('[mines_gnadigen_herrn|msgh%en $ die jurisdiktion auf den beide', 
                              '[mines_gnadigen_herrn|msgh%en] $ die jurisdiktion auf den beide',
                              '[mines_gnadigen_herrn|msgh%en $ die jurisdiktion auf den beide'),
                             ('sicut in [literis|l%ris] suis infrascriptis|infrasciptis] lucidius |pleniusque declarabitur|declarabitr Diligenter| inspicerem|inspic%em ac [legerem|leg%em [ipsorumque|ip%or%_q% |tenorem fideliter',
                              'sicut in [literis|l%ris] suis [infrascriptis|infrasciptis] lucidius [|pleniusque] [declarabitur|declarabitr] [Diligenter|] [inspicerem|inspic%em] ac [legerem|leg%em] [ipsorumque|ip%or%_q%] [|tenorem] fideliter',
                              'sicut in [literis|l%ris] suis infrascriptis|infrasciptis] lucidius |pleniusque declarabitur|declarabitr Diligenter| inspicerem|inspic%em ac [legerem|leg%em [ipsorumque|ip%or%_q% |tenorem fideliter')
                             ])
def test_normalize_annotations( input_str, expected_normalized, expected_orig):

    left, right = normalize_annotations( input_str )
    assert left == expected_normalized
    assert right== expected_orig

